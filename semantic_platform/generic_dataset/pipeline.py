from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Any

import networkx as nx
from pydantic import ValidationError

from ..graph import build_graph, export_graph
from ..models import Concept, Evidence, Relationship
from ..ontology import stable_id, validate_ontology


MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_ROWS = 10_000
MAX_COLUMNS = 100
MAX_CELL_CHARS = 2_000
MAX_UNIQUE_VALUES_PER_COLUMN = 500
MAX_RELATIONSHIP_FIELDS = 12
ALLOWED_EXTENSIONS = {".csv", ".json", ".xlsx"}


class DatasetValidationError(ValueError):
    """Raised when uploaded tabular input is unsafe or cannot be modelled."""


def _slug(value: str) -> str:
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", ascii_value).strip("_")[:48] or "field"


def _safe_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)[:MAX_CELL_CHARS]


def _coerce_column_values(rows: list[dict[str, Any]], columns: list[str]) -> None:
    """Interpret consistent CSV numeric/date strings before profiling."""
    for column in columns:
        values = [row.get(column) for row in rows if row.get(column) not in (None, "")]
        if not values or not all(isinstance(value, str) for value in values):
            continue
        numeric: list[int | float] = []
        for value in values:
            try:
                parsed = float(value.replace(",", "").strip())
                if not math.isfinite(parsed):
                    raise ValueError
                numeric.append(int(parsed) if parsed.is_integer() else parsed)
            except (ValueError, AttributeError):
                numeric = []
                break
        if numeric and len(numeric) == len(values):
            iterator = iter(numeric)
            for row in rows:
                if row.get(column) not in (None, ""):
                    row[column] = next(iterator)
            continue
        parsed_dates: list[str] = []
        for value in values:
            try:
                parsed_dates.append(datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat())
            except ValueError:
                parsed_dates = []
                break
        if parsed_dates and len(parsed_dates) == len(values):
            iterator = iter(parsed_dates)
            for row in rows:
                if row.get(column) not in (None, ""):
                    row[column] = next(iterator)


def _parse_records(filename: str, payload: bytes) -> list[dict[str, Any]]:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise DatasetValidationError("Supported formats are CSV, JSON and XLSX.")
    if len(payload) > MAX_UPLOAD_BYTES:
        raise DatasetValidationError("Dataset exceeds the 8 MiB upload limit.")
    try:
        if suffix == ".csv":
            text = payload.decode("utf-8-sig")
            rows = list(csv.DictReader(io.StringIO(text)))
        elif suffix == ".json":
            raw = json.loads(payload.decode("utf-8-sig"))
            if isinstance(raw, dict):
                raw = raw.get("records", raw.get("data", raw))
            if not isinstance(raw, list):
                raise DatasetValidationError("JSON must contain an array of record objects (or a records/data array).")
            rows = raw
        else:
            try:
                import pandas as pd
            except ImportError as exc:
                raise DatasetValidationError("XLSX upload requires openpyxl; use CSV or JSON in this deployment.") from exc
            rows = pd.read_excel(io.BytesIO(payload), dtype=object).to_dict(orient="records")
    except (UnicodeDecodeError, json.JSONDecodeError, csv.Error, ValueError) as exc:
        if isinstance(exc, DatasetValidationError):
            raise
        raise DatasetValidationError(f"Cannot parse uploaded {suffix[1:].upper()} file: {exc}") from exc
    if not rows:
        raise DatasetValidationError("The dataset contains no records.")
    if len(rows) > MAX_ROWS:
        raise DatasetValidationError(f"Dataset has {len(rows)} rows; limit is {MAX_ROWS}.")
    if not all(isinstance(row, dict) for row in rows):
        raise DatasetValidationError("Every JSON row must be an object with named fields.")
    columns = list(dict.fromkeys(str(key).strip() for row in rows for key in row if str(key).strip()))
    if not columns or len(columns) > MAX_COLUMNS:
        raise DatasetValidationError(f"Dataset must contain between 1 and {MAX_COLUMNS} columns.")
    if any(len(name) > 100 for name in columns):
        raise DatasetValidationError("Column names must be at most 100 characters.")
    clean: list[dict[str, Any]] = []
    for row_number, row in enumerate(rows, start=1):
        normalised = {str(k).strip(): _safe_value(v) for k, v in row.items() if str(k).strip()}
        if any(isinstance(v, str) and len(v) > MAX_CELL_CHARS for v in normalised.values()):
            raise DatasetValidationError(f"A cell in row {row_number} exceeds {MAX_CELL_CHARS} characters.")
        clean.append(normalised)
    return clean


def _column_kind(values: list[Any]) -> tuple[str, str]:
    non_null = [v for v in values if v not in (None, "")]
    if not non_null:
        return "attribute", "Unknown"
    if all(isinstance(v, bool) for v in non_null):
        return "attribute", "Boolean"
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in non_null):
        return "measure", "Numeric"
    date_like = 0
    for value in non_null[:100]:
        if isinstance(value, (date, datetime)):
            date_like += 1
        elif isinstance(value, str):
            try:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
                date_like += 1
            except ValueError:
                pass
    if date_like / min(len(non_null), 100) >= 0.8:
        return "time_dimension", "Date/time"
    distinct = len({str(v) for v in non_null})
    ratio = distinct / len(non_null)
    if ratio <= 0.5 and distinct <= MAX_UNIQUE_VALUES_PER_COLUMN:
        return "categorical_dimension", "Categorical"
    return "attribute", "Text"


class DatasetPipeline:
    """A bounded, evidence-labelled semantic bootstrapper for arbitrary tabular datasets."""

    def __init__(self, root: Path):
        self.root = root

    def process(self, filename: str, payload: bytes, dataset_name: str | None = None,
                *, temporary: bool = False) -> dict[str, Any]:
        rows = _parse_records(filename, payload)
        columns = list(rows[0])
        if any(set(row) - set(columns) for row in rows):
            columns = list(dict.fromkeys(key for row in rows for key in row))
        _coerce_column_values(rows, columns)
        dataset_label = (dataset_name or Path(filename).stem).strip()[:80] or "Uploaded dataset"
        dataset_id = stable_id("dataset", hashlib.sha256(payload).hexdigest())
        namespace = _slug(dataset_label)
        digest = hashlib.sha256(payload).hexdigest()
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        records_by_column = {column: [row.get(column) for row in rows] for column in columns}
        profile: list[dict[str, Any]] = []
        concepts: list[Concept] = []
        relationships: list[Relationship] = []
        evidence_id = f"ev:{namespace}:upload"
        evidence = [Evidence(
            id=evidence_id, kind="uploaded_dataset", source=filename,
            locator=f"uploaded file; {len(rows)} rows × {len(columns)} columns",
            retrieved_at=now, sha256=digest,
            note="Relationships generated from repeated values are inferred patterns, not declared business rules.",
        )]
        dataset_concept = Concept(
            id=f"{namespace}:dataset:{dataset_id.rsplit(':',1)[-1]}", name=dataset_label,
            definition=f"Uploaded tabular dataset with {len(rows)} rows and {len(columns)} columns.",
            concept_type="dataset", origin="metadata_derived", source_refs=[evidence_id],
            mappings={"dataset_id": dataset_id, "file_name": Path(filename).name},
        )
        concepts.append(dataset_concept)
        column_concepts: dict[str, Concept] = {}
        entity_columns: list[str] = []
        for column in columns:
            values = records_by_column[column]
            role, dtype = _column_kind(values)
            unique = list(dict.fromkeys(str(v) for v in values if v not in (None, "")))
            profile.append({"field": column, "field_id": _slug(column), "inferred_role": role,
                            "inferred_type": dtype, "null_count": sum(v in (None, "") for v in values),
                            "distinct_count": len(unique), "sample_values": unique[:5]})
            concept = Concept(
                id=f"{namespace}:field:{_slug(column)}", name=column,
                definition=f"Dataset field '{column}' inferred as {role} ({dtype}); review the inferred role before relying on it.",
                concept_type=role, origin="metadata_derived", source_refs=[evidence_id],
                mappings={"dataset_id": dataset_id, "field": column, "inferred_type": dtype},
                parent_ids=[dataset_concept.id], validation_status="candidate",
            )
            concepts.append(concept)
            column_concepts[column] = concept
            relationships.append(Relationship(
                id=stable_id("rel", f"{dataset_concept.id}|has_field|{concept.id}"),
                source_id=dataset_concept.id, target_id=concept.id,
                relationship_type="has_measure" if role == "measure" else "classified_by",
                description=f"Dataset contains field {column}.", classification="structural",
                evidence_refs=[evidence_id], evidence_grade="source_file_schema",
                confidence=1.0, observed_or_inferred="observed", validation_status="validated",
            ))
            if role in {"categorical_dimension", "attribute"} and len(unique) <= 200 and len(unique) > 1:
                entity_columns.append(column)
        # Preserve a normalized, row-level observation model. This allows
        # later dataset-specific query adapters to aggregate measures without
        # treating a field's presence in a schema as a relationship fact.
        normalized_rows = [
            {column: _safe_value(row.get(column)) for column in columns}
            for row in rows
        ]
        # Emit value nodes for small categorical dimensions. This is intentionally
        # capped to stop high-cardinality IDs (e.g. transaction IDs) exploding graphs.
        for column in entity_columns:
            parent = column_concepts[column]
            for value in dict.fromkeys(str(v) for v in records_by_column[column] if v not in (None, "")):
                value_id = f"{namespace}:value:{_slug(column)}:{hashlib.sha1(value.encode()).hexdigest()[:10]}"
                value_concept = Concept(
                    id=value_id, name=value[:100], definition=f"Observed value for field {column}.",
                    concept_type="dimension_value", origin="metadata_derived", source_refs=[evidence_id],
                    mappings={"dataset_id": dataset_id, "field": column, "value": value},
                    parent_ids=[parent.id], validation_status="candidate",
                )
                concepts.append(value_concept)
                relationships.append(Relationship(
                    id=stable_id("rel", f"{parent.id}|has_value|{value_id}"),
                    source_id=parent.id, target_id=value_id, relationship_type="part_of",
                    description=f"{value} is an observed value of {column}.", classification="structural",
                    evidence_refs=[evidence_id], evidence_grade="source_file_value",
                    confidence=1.0, observed_or_inferred="observed", validation_status="validated",
                ))
        # Heuristic associations between fields that co-occur in records. Mark
        # them inferred and unverified; they never become causal edges.
        relation_columns = entity_columns[:MAX_RELATIONSHIP_FIELDS]
        for index, left in enumerate(relation_columns):
            for right in relation_columns[index + 1:]:
                pairs = {(str(row.get(left)), str(row.get(right))) for row in rows
                         if row.get(left) not in (None, "") and row.get(right) not in (None, "")}
                if not pairs:
                    continue
                relationships.append(Relationship(
                    id=stable_id("rel", f"{column_concepts[left].id}|co_occurs|{column_concepts[right].id}"),
                    source_id=column_concepts[left].id, target_id=column_concepts[right].id,
                    relationship_type="statistical_association",
                    description=f"Fields {left} and {right} co-occur in {len(pairs)} distinct value pairs; this is not a causal claim.",
                    classification="statistical", evidence_refs=[evidence_id],
                    evidence_grade="row_cooccurrence_inferred", confidence=None,
                    observed_or_inferred="inferred", validation_status="candidate",
                    method="Distinct pair co-occurrence in uploaded rows; no significance or causal test applied.",
                ))
        errors = validate_ontology(concepts, relationships, evidence)
        if errors:
            raise DatasetValidationError("Generated semantic candidate failed validation: " + "; ".join(errors[:8]))
        graph = build_graph(concepts, relationships)
        if temporary:
            # Public review uploads are deliberately in-memory only; no files
            # are written to the ephemeral Render filesystem.
            output_dir = None
            graph_path = None
            graph_export = "temporary://in-memory"
        else:
            output_dir = self.root / "data" / "datasets" / dataset_id.rsplit(":", 1)[-1]
            output_dir.mkdir(parents=True, exist_ok=True)
            graph_path = output_dir / "knowledge_graph.json"
            graph_export = str(graph_path.relative_to(self.root)).replace("\\", "/")
            export_graph(graph, graph_path)
        # Export exact edge-specific paths and their evidence for the public
        # reviewer workflow. Inferred edges remain explicitly marked.
        candidate_pairs = []
        for left in range(min(len(entity_columns), 12)):
            for right in range(left + 1, min(len(entity_columns), 12)):
                candidate_pairs.append((entity_columns[left], entity_columns[right]))
        traversals = []
        for left, right in candidate_pairs[:20]:
            source_id, target_id = column_concepts[left].id, column_concepts[right].id
            node_paths = nx.all_simple_paths(graph, source_id, target_id, cutoff=2)
            found = []
            for node_path in node_paths:
                for source_node, target_node in zip(node_path, node_path[1:]):
                    for edge_key, edge_data in graph.get_edge_data(source_node, target_node, default={}).items():
                        found.append({"id": str(edge_key), "source": source_node, "target": target_node,
                                      "relationship_type": edge_data["relationship_type"],
                                      "classification": edge_data["classification"],
                                      "evidence_refs": edge_data["evidence_refs"],
                                      "evidence_grade": edge_data["evidence_grade"],
                                      "observed_or_inferred": edge_data["observed_or_inferred"],
                                      "validation_status": edge_data["validation_status"]})
                if found:
                    break
            if found:
                traversals.append({"source": source_id, "target": target_id, "edges": found})
        serialised = {
            "dataset_id": dataset_id, "name": dataset_label, "source_file": Path(filename).name,
            "created_at": now, "sha256": digest, "row_count": len(rows), "column_count": len(columns),
            "profile": profile,
            "normalized_data_model": {"row_count": len(normalized_rows), "columns": columns,
                                       "sample_rows": normalized_rows[:10],
                                       "records_sha256": hashlib.sha256(json.dumps(normalized_rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()},
            "ontology": {"version": "candidate-0.1", "status": "candidate_requires_review",
                         "concepts": [x.model_dump(mode="json") for x in concepts],
                         "relationships": [x.model_dump(mode="json") for x in relationships],
                         "evidence": [x.model_dump(mode="json") for x in evidence]},
            "graph": {"nodes": graph.number_of_nodes(), "edges": graph.number_of_edges(),
                      "path": graph_export},
            "traversal_evidence": traversals,
            "limits": ["Column roles and semantic labels are heuristic candidates; review them.",
                       "Field co-occurrence is inferred, not a verified business relationship.",
                       "No causal relationship is generated from co-occurrence.",
                       "High-cardinality categorical fields are retained as fields but not expanded into value nodes."],
        }
        if not temporary:
            profile_path = output_dir / "dataset_profile.json"
            profile_path.write_text(json.dumps(serialised, ensure_ascii=False, indent=2), encoding="utf-8")
        return serialised

