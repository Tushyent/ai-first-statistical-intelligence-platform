from __future__ import annotations

import json
import hashlib
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal, Type

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, field_validator

from .data_source import MoSPICpiClient, load_filter_metadata, normalise_record
from .graph import build_graph, edge_specific_paths, export_graph, find_paths
from .models import Concept, Evidence, Observation, Relationship
from .ontology import build_ontology, propose_metadata_update, save_ontology, validate_ontology

logger = logging.getLogger(__name__)


class EmptyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PathInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    target_id: str
    max_depth: int = Field(default=6, ge=1, le=12)
    include_hypotheses: bool = False


class NodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    node_id: str


class RecordQueryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filters: dict[str, StrictStr | StrictInt] = Field(default_factory=dict)
    max_pages: int = Field(default=1, ge=1, le=20, strict=True)
    page_size: int = Field(default=100, ge=10, le=100, strict=True)

    @field_validator("filters")
    @classmethod
    def validate_filters(cls, filters: dict[str, StrictStr | StrictInt]) -> dict[str, StrictStr | StrictInt]:
        permitted = {"series", "year", "month_code", "state_code", "sector_code", "division_code",
                     "group_code", "class_code", "sub_class_code", "item_code", "imputation_code"}
        unknown = set(filters) - permitted
        if unknown:
            raise ValueError(f"Unsupported CPI filter(s): {', '.join(sorted(unknown))}")
        for key, value in filters.items():
            if isinstance(value, bool) or not str(value).strip() or len(str(value)) > 80:
                raise ValueError(f"Invalid scalar value for CPI filter {key!r}")
            if key in permitted - {"series", "imputation_code"} and not str(value).isdigit():
                raise ValueError(f"CPI filter {key!r} must be a non-negative integer code")
            if key == "month_code" and not 1 <= int(value) <= 12:
                raise ValueError("month_code must be between 1 and 12")
            if key == "year" and not 1900 <= int(value) <= 2100:
                raise ValueError("year must be a four-digit calendar year between 1900 and 2100")
        return filters


class RecordValidationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record: dict[str, Any]
    source_url: str = "https://api.mospi.gov.in/api/cpi/getCPIData"


class ConceptProposalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concept: dict[str, Any]
    relationships: list[dict[str, Any]] = Field(default_factory=list)


class VersionCompareInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")


class RelationshipValidationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relationship: dict[str, Any]


class ToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class MetadataSummaryOutput(BaseModel):
    counts: dict[str, int]
    source: str
    path: str


class RecordFetchOutput(BaseModel):
    source_kind: Literal["live_api_snapshot"]
    base_year: Literal[2024]
    record_count: int = Field(ge=0)
    pages_requested_max: int = Field(ge=1, le=20)
    records: list[dict[str, Any]]


class DatasetSchemaOutput(BaseModel):
    base_year: Literal[2024]
    dimensions: list[str]
    field_counts: dict[str, int]


class OntologyCandidateOutput(BaseModel):
    valid: bool
    in_sync: bool
    candidate_sha256: str
    canonical_sha256: str
    concept_count: int
    relationship_count: int
    evidence_count: int
    metadata_dimension_counts: dict[str, int]
    concept_ids_added: list[str]
    concept_ids_removed: list[str]
    relationship_ids_added: list[str]
    relationship_ids_removed: list[str]


class PeriodComparisonOutput(BaseModel):
    dataset: str
    base_year: Literal[2024]
    series: str
    query_started_at: str
    query_started_at_by_month: dict[str, str]
    retrieved_at: str
    retrieved_at_by_month: dict[str, str]
    fetch_run_ids: dict[str, str] | None = None
    period_from: dict[str, Any]
    period_to: dict[str, Any]
    filters_resolved_from_metadata: dict[str, Any]
    page_size: int
    page_counts: dict[str, int]
    division_count: int
    observations: dict[str, dict[str, dict[str, Any]]]
    changes: list[dict[str, Any]]
    interpretation_limits: list[str]
    raw_page_files: list[dict[str, Any]]


class OntologyValidationOutput(BaseModel):
    errors: list[str]
    concept_count: int
    relationship_count: int


class GraphBuildOutput(BaseModel):
    nodes: int
    edges: int
    export: str


class GraphPathsOutput(BaseModel):
    paths: list[dict[str, Any]]
    include_hypotheses: bool


class NodeEvidenceOutput(BaseModel):
    concept: dict[str, Any]
    incoming: list[dict[str, Any]]
    outgoing: list[dict[str, Any]]


class CpiRecordValidationOutput(BaseModel):
    valid: Literal[True]
    observation: dict[str, Any]
    release_status_note: str


class OntologyProposalOutput(BaseModel):
    proposal_id: str
    base_concept_count: int
    base_relationship_count: int | None = None
    base_version: str
    new_concepts: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    new_relationships: list[dict[str, Any]]
    relationship_conflicts: list[dict[str, Any]]
    requires_human_approval: bool
    status: Literal["pending_review"]


class OntologyVersionCompareOutput(BaseModel):
    from_version: str
    to_version: str
    added_concepts: list[str]
    removed_concepts: list[str]
    changed_concepts: list[str]


class RelationshipValidationOutput(BaseModel):
    valid: bool
    findings: list[str]
    relationship_id: str


class GoldenEvaluationOutput(BaseModel):
    total: int
    passed: int
    results: list[dict[str, Any]]
    metrics: dict[str, Any]
    note: str


class TypedTool:
    def __init__(
        self,
        name: str,
        description: str,
        input_model: Type[BaseModel],
        fn: Callable[..., dict[str, Any]],
        output_model: Type[BaseModel],
    ):
        self.name, self.description, self.input_model, self.fn = name, description, input_model, fn
        self.output_model = output_model

    def invoke(self, arguments: dict[str, Any]) -> ToolResult:
        started = time.perf_counter()
        try:
            parsed = self.input_model.model_validate(arguments)
            output = self.fn(**parsed.model_dump())
            validated_output = self.output_model.model_validate(output)
            result = ToolResult(ok=True, data=validated_output.model_dump(mode="json"))
        except Exception as exc:  # Tool boundary converts operational errors into inspectable results.
            logger.exception("Tool %s failed", self.name)
            result = ToolResult(ok=False, error=f"{type(exc).__name__}: {exc}")
        duration = (time.perf_counter() - started) * 1000
        logger.info("tool=%s status=%s duration_ms=%.2f", self.name, "ok" if result.ok else "error", duration)
        return result


class ToolRegistry:
    def __init__(self, root: Path, mospi_client: MoSPICpiClient | None = None):
        self.root = root
        self.metadata_path = root / "data/metadata/cpi_filter_metadata.json"
        self.ontology_path = root / "ontology/cpi_ontology.json"
        self.graph_path = root / "data/processed/knowledge_graph.json"
        self.mospi_client = mospi_client or MoSPICpiClient(root=root)
        self.tools: dict[str, TypedTool] = {}
        self._register()

    def register(self, tool: TypedTool) -> None:
        if tool.name in self.tools:
            raise ValueError(f"Tool {tool.name} already registered")
        self.tools[tool.name] = tool

    def invoke(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        if name not in self.tools:
            return ToolResult(ok=False, error=f"Unknown tool: {name}")
        return self.tools[name].invoke(arguments)

    def describe(self) -> list[dict[str, Any]]:
        return [{"name": x.name, "description": x.description,
                 "input_schema": x.input_model.model_json_schema(),
                 "output_schema": x.output_model.model_json_schema(),
                 "result_envelope_schema": ToolResult.model_json_schema()} for x in self.tools.values()]

    def _load_ontology(self) -> tuple[list[Concept], list[Relationship], list[Evidence]]:
        payload = json.loads(self.ontology_path.read_text(encoding="utf-8"))
        return ([Concept.model_validate(x) for x in payload["concepts"]],
                [Relationship.model_validate(x) for x in payload["relationships"]],
                [Evidence.model_validate(x) for x in payload["evidence"]])

    def _load_graph(self):
        concepts, relationships, _ = self._load_ontology()
        return build_graph(concepts, relationships)

    def _register(self) -> None:
        self.register(TypedTool("fetch_cpi_metadata", "Read the locally pinned official CPI filter metadata.", EmptyInput,
            lambda: {"counts": {k: len(v) for k, v in load_filter_metadata(self.metadata_path).items() if isinstance(v, list)},
                     "source": "MoSPI eSankhyiki live metadata snapshot", "path": "data/metadata/cpi_filter_metadata.json"}, MetadataSummaryOutput))
        self.register(TypedTool("fetch_cpi_records", "Fetch filtered CPI observations from the live MoSPI API with pagination and immutable raw snapshots.", RecordQueryInput,
            self._fetch_records_tool, RecordFetchOutput))
        self.register(TypedTool("inspect_dataset_schema", "Inspect the base-year-2024 CPI hierarchy and available dimensions.", EmptyInput,
            lambda: {"base_year": 2024, "dimensions": list(load_filter_metadata(self.metadata_path).keys()),
                     "field_counts": {k: len(v) for k, v in load_filter_metadata(self.metadata_path).items() if isinstance(v, list)}}, DatasetSchemaOutput))
        self.register(TypedTool("generate_ontology_candidate", "Build and validate a non-published ontology candidate from the pinned official CPI metadata snapshot and compare it with the canonical ontology.", EmptyInput,
            self._generate_ontology_candidate_tool, OntologyCandidateOutput))
        self.register(TypedTool("compare_cpi_periods", "Validate and compare the live All-India/Combined CPI division observations for September and October 2026; descriptive only.", EmptyInput,
            self._compare_cpi_periods_tool, PeriodComparisonOutput))
        self.register(TypedTool("validate_ontology", "Validate concept IDs, parents, edges, evidence and causal classifications.", EmptyInput,
            lambda: {"errors": validate_ontology(*self._load_ontology()), "concept_count": len(self._load_ontology()[0]),
                     "relationship_count": len(self._load_ontology()[1])}, OntologyValidationOutput))
        self.register(TypedTool("build_knowledge_graph", "Build a directed multigraph from the validated CPI ontology and export it.", EmptyInput,
            self._build_graph_tool, GraphBuildOutput))
        self.register(TypedTool("find_graph_paths", "Find a bounded path and return the edge classifications.", PathInput,
            self._find_paths_tool, GraphPathsOutput))
        self.register(TypedTool("get_node_evidence", "Return a concept definition and the relationships/evidence attached to it.", NodeInput,
            self._node_evidence_tool, NodeEvidenceOutput))
        self.register(TypedTool("validate_cpi_record", "Validate and normalize a single source CPI observation; absent release status remains unknown.", RecordValidationInput,
            self._validate_record_tool, CpiRecordValidationOutput))
        self.register(TypedTool("generate_ontology_proposal", "Create an isolated ontology update proposal from a typed concept candidate.", ConceptProposalInput,
            self._generate_proposal_tool, OntologyProposalOutput))
        self.register(TypedTool("compare_ontology_versions", "Compare a stored ontology version with the current metadata-derived ontology.", VersionCompareInput,
            self._compare_versions_tool, OntologyVersionCompareOutput))
        self.register(TypedTool("traverse_graph", "Traverse a bounded graph path and return edge evidence; same safe contract as find_graph_paths.", PathInput,
            self._find_paths_tool, GraphPathsOutput))
        self.register(TypedTool("validate_relationship", "Validate a proposed relationship against known concepts, relationship taxonomy and evidence.", RelationshipValidationInput,
            self._validate_relationship_tool, RelationshipValidationOutput))
        self.register(TypedTool("run_golden_evaluation", "Execute the deterministic labelled graph and agent acceptance set.", EmptyInput,
            self._run_evaluation_tool, GoldenEvaluationOutput))

    def _fetch_records_tool(self, filters: dict[str, Any], max_pages: int = 1, page_size: int = 100) -> dict[str, Any]:
        metadata = load_filter_metadata(self.metadata_path)
        lookup = {
            "series": ("series", "series"), "year": ("year", "year"),
            "month_code": ("month", "month_code"), "state_code": ("state", "state_code"),
            "sector_code": ("sector", "sector_code"), "division_code": ("division", "division_code"),
            "group_code": ("group", "group_code"), "class_code": ("Class", "class_code"),
            "sub_class_code": ("sub_class", "sub_class_code"), "item_code": ("item", "item_code"),
            "imputation_code": ("imputation", "imputation_code"),
        }
        for key, value in filters.items():
            collection, field = lookup[key]
            allowed_values = {str(row[field]) for row in metadata.get(collection, []) if field in row}
            if str(value) not in allowed_values:
                raise ValueError(f"Unsupported {key} value {value!r}; resolve it from the pinned official metadata first")
        params = {**filters, "limit": page_size}
        records = self.mospi_client.fetch_all(params, max_pages=max_pages)
        return {"source_kind": "live_api_snapshot", "base_year": 2024, "record_count": len(records),
                "pages_requested_max": max_pages, "records": records}

    def _generate_ontology_candidate_tool(self) -> dict[str, Any]:
        metadata = load_filter_metadata(self.metadata_path)
        manifest_path = self.root / "data/metadata/source_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        metadata_manifest_entry = next((item for item in manifest.get("files", [])
                                        if item.get("path") == "data/metadata/cpi_filter_metadata.json"), {})
        provenance = {"sha256": metadata_manifest_entry.get("sha256"),
                      "retrieved_at": manifest.get("retrieved_at"),
                      "as_of": None}
        concepts, relationships, evidence = build_ontology(metadata, provenance)
        findings = validate_ontology(concepts, relationships, evidence)
        if findings:
            raise ValueError("Generated ontology candidate is invalid: " + "; ".join(findings[:10]))
        candidate = {
            "concepts": [item.model_dump(mode="json") for item in concepts],
            "relationships": [item.model_dump(mode="json") for item in relationships],
            "evidence": [item.model_dump(mode="json") for item in evidence],
        }
        canonical_payload = json.loads(self.ontology_path.read_text(encoding="utf-8"))
        encode = lambda value: json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        candidate_metadata_concepts = [item for item in candidate["concepts"] if item["origin"] == "metadata_derived"]
        canonical_metadata_concepts = [item for item in canonical_payload["concepts"] if item["origin"] == "metadata_derived"]
        candidate_ids = {item["id"] for item in candidate_metadata_concepts}
        canonical_ids = {item["id"] for item in canonical_metadata_concepts}
        candidate_metadata_edges = [item for item in candidate["relationships"] if item["classification"] == "structural" and item["source_id"] in candidate_ids and item["target_id"] in candidate_ids]
        canonical_metadata_edges = [item for item in canonical_payload["relationships"] if item["classification"] == "structural" and item["source_id"] in canonical_ids and item["target_id"] in canonical_ids]
        candidate_edge_ids = {item["id"] for item in candidate_metadata_edges}
        canonical_edge_ids = {item["id"] for item in canonical_metadata_edges}
        candidate_evidence = [item for item in candidate["evidence"] if item["id"] == "ev:mospi-cpi-filter-metadata"]
        canonical_evidence = [item for item in canonical_payload["evidence"] if item["id"] == "ev:mospi-cpi-filter-metadata"]
        candidate_contract = {"concepts": candidate_metadata_concepts, "relationships": candidate_metadata_edges, "evidence": candidate_evidence}
        canonical_contract = {"concepts": canonical_metadata_concepts, "relationships": canonical_metadata_edges, "evidence": canonical_evidence}
        candidate_text, canonical_text = encode(candidate_contract), encode(canonical_contract)
        candidate_hash = __import__("hashlib").sha256(candidate_text.encode("utf-8")).hexdigest()
        canonical_hash = __import__("hashlib").sha256(canonical_text.encode("utf-8")).hexdigest()
        return {
            "valid": True,
            "in_sync": candidate_hash == canonical_hash,
            "candidate_sha256": candidate_hash,
            "canonical_sha256": canonical_hash,
            "concept_count": len(concepts),
            "relationship_count": len(relationships),
            "evidence_count": len(evidence),
            "metadata_dimension_counts": {key: len(value) for key, value in metadata.items() if isinstance(value, list)},
            "concept_ids_added": sorted(candidate_ids - canonical_ids),
            "concept_ids_removed": sorted(canonical_ids - candidate_ids),
            "relationship_ids_added": sorted(candidate_edge_ids - canonical_edge_ids),
            "relationship_ids_removed": sorted(canonical_edge_ids - candidate_edge_ids),
        }

    def _compare_cpi_periods_tool(self) -> dict[str, Any]:
        path = self.root / "data/processed/cpi_division_comparison_2026_sep_oct_live.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("base_year") != 2024 or payload.get("division_count") != 13:
            raise ValueError("CPI division comparison has an unsupported base year or division count")
        metadata = load_filter_metadata(self.metadata_path)
        expected_divisions = {str(row["division_name"]) for row in metadata.get("division", [])}
        raw_hashes_by_month: dict[str, set[str]] = {"September": set(), "October": set()}
        raw_snapshots: list[tuple[Path, dict[str, Any]]] = []
        for item in payload.get("raw_page_files", []):
            raw_path = self.root / item["path"]
            if not raw_path.exists() or hashlib.sha256(raw_path.read_bytes()).hexdigest() != item.get("sha256"):
                raise ValueError(f"Raw CPI page is missing or its file checksum changed: {item.get('path')}")
            snapshot = json.loads(raw_path.read_text(encoding="utf-8"))
            raw_snapshots.append((raw_path, snapshot))
            params = snapshot.get("params", {})
            month_code = str(params.get("month_code"))
            month = next((m for m in ("September", "October")
                          if month_code == str(payload.get("period_from" if m == "September" else "period_to", {}).get("month_code"))), None)
            if month is None:
                raise ValueError(f"Unexpected raw CPI page month in {raw_path.name}")
            rows = snapshot.get("response", {}).get("data", [])
            if not isinstance(rows, list):
                raise ValueError(f"Raw CPI page {raw_path.name} has a non-list data payload")
            for row in rows:
                if row.get("month") is not None and str(row.get("month")).casefold() != month.casefold():
                    raise ValueError(f"Raw CPI page {raw_path.name} contains a record outside its requested month")
                if row.get("year") is not None and str(row.get("year")) != "2026":
                    raise ValueError(f"Raw CPI page {raw_path.name} contains a record outside year 2026")
                if row.get("base_year") is not None and str(row.get("base_year")) != "2024":
                    raise ValueError(f"Raw CPI page {raw_path.name} contains a record outside base year 2024")
                canonical = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                raw_hashes_by_month[month].add(hashlib.sha256(canonical.encode("utf-8")).hexdigest())
        if not any(raw_hashes_by_month.values()):
            raise ValueError("No raw CPI page records were available to verify the division comparison")

        # New snapshots must prove their own complete, isolated collection run.
        # Older immutable snapshots remain usable only through their explicit
        # legacy marker; they are never silently upgraded to run-verified status.
        run_ids = payload.get("fetch_run_ids")
        legacy = payload.get("collection_run_status") == "legacy_snapshot_without_fetch_run_id"
        if run_ids is None and not legacy:
            raise ValueError("CPI comparison has no per-month fetch-run provenance or explicit legacy marker")
        if run_ids is not None:
            if legacy or any(not snapshot.get("fetch_run_id") for _, snapshot in raw_snapshots):
                raise ValueError("CPI comparison mixes run-identified metadata with legacy/unlabelled raw pages")
            if not isinstance(run_ids, dict) or set(run_ids) != {"September", "October"}:
                raise ValueError("CPI comparison must contain separate September and October fetch-run IDs")
            if not all(isinstance(run_ids[m], str) and run_ids[m].strip() for m in ("September", "October")) or run_ids["September"] == run_ids["October"]:
                raise ValueError("CPI comparison requires two distinct non-empty monthly fetch-run IDs")
            page_counts = payload.get("page_counts", {})
            if not isinstance(page_counts, dict):
                raise ValueError("CPI comparison page_counts must be an object")
            if set(page_counts) != {"September", "October"} or any(
                isinstance(page_counts[m], bool) or not isinstance(page_counts[m], int) or not 1 <= page_counts[m] <= 20
                for m in ("September", "October")
            ):
                raise ValueError("CPI comparison page_counts must contain valid September and October counts")
            expected_raw_paths = {str(item["path"]) for item in payload.get("raw_page_files", [])}
            if len(expected_raw_paths) != len(raw_snapshots):
                raise ValueError("CPI comparison raw-page manifest contains duplicate paths")
            expected_month_pages = {
                (month, page)
                for month in ("September", "October")
                for page in range(1, page_counts[month] + 1)
            }
            observed_month_pages: set[tuple[str, int]] = set()
            observed_paths: set[str] = set()
            for raw_path, snapshot in raw_snapshots:
                params = snapshot.get("params", {})
                month_code = str(params.get("month_code"))
                month = next((m for m in ("September", "October")
                              if month_code == str(payload.get("period_from" if m == "September" else "period_to", {}).get("month_code"))), None)
                if month is None:
                    raise ValueError(f"Unexpected raw CPI page month in {raw_path.name}")
                if snapshot.get("fetch_run_id") != run_ids[month]:
                    raise ValueError(f"Raw CPI page {raw_path.name} has a mismatched monthly fetch-run ID")
                page = int(params.get("page", 0))
                key = (month, page)
                if key not in expected_month_pages or key in observed_month_pages:
                    raise ValueError(f"Unexpected or duplicate raw CPI page {month} page {page}")
                observed_month_pages.add(key)
                observed_paths.add(str(raw_path.relative_to(self.root)).replace("\\", "/"))
            if observed_month_pages != expected_month_pages or observed_paths != expected_raw_paths:
                raise ValueError("CPI raw-page manifest does not exactly match the two declared monthly fetch runs")
            for month in ("September", "October"):
                month_pages = []
                for raw_path, snapshot in raw_snapshots:
                    params = snapshot.get("params", {})
                    if str(params.get("month_code")) != str(payload.get("period_from" if month == "September" else "period_to", {}).get("month_code")):
                        continue
                    if snapshot.get("fetch_run_id") != run_ids[month]:
                        continue
                    if str(params.get("base_year")) != "2024" or str(params.get("year")) != "2026":
                        raise ValueError(f"{month} snapshot has an unexpected CPI base year or year")
                    if params.get("series") != payload.get("series"):
                        raise ValueError(f"{month} snapshot has an unexpected CPI series")
                    try:
                        limit = int(params.get("limit"))
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"{month} snapshot has an invalid page limit") from exc
                    if isinstance(params.get("limit"), bool) or limit != 100:
                        raise ValueError(f"{month} snapshot page limit must be 100")
                    if str(params.get("state_code")) != str(payload.get("filters_resolved_from_metadata", {}).get("state_code")):
                        raise ValueError(f"{month} snapshot has an unexpected state filter")
                    if str(params.get("sector_code")) != str(payload.get("filters_resolved_from_metadata", {}).get("sector_code")):
                        raise ValueError(f"{month} snapshot has an unexpected sector filter")
                    page = int(params.get("page", 0))
                    meta = snapshot.get("response", {}).get("meta_data", {})
                    if int(meta.get("page", 0)) != page:
                        raise ValueError(f"{month} raw snapshot page metadata does not match requested page")
                    if int(meta.get("totalPages", 0)) != int(page_counts.get(month, 0)):
                        raise ValueError(f"{month} raw snapshot totalPages does not match comparison manifest")
                    retrieved = datetime.fromisoformat(snapshot["retrieved_at"])
                    if retrieved.tzinfo is None or retrieved.utcoffset() is None:
                        raise ValueError(f"{month} raw snapshot timestamp must include a timezone")
                    month_pages.append((page, retrieved, raw_path))
                numbers = [page for page, _, _ in month_pages]
                expected = list(range(1, int(page_counts.get(month, 0)) + 1))
                if sorted(numbers) != expected:
                    raise ValueError(f"{month} fetch run pages are incomplete or duplicated: expected {expected}, found {sorted(numbers)}")
                if [stamp for _, stamp, _ in sorted(month_pages)] != sorted(stamp for _, stamp, _ in month_pages):
                    raise ValueError(f"{month} page retrieval timestamps are not ordered")
                started = payload.get("query_started_at_by_month", {}).get(month)
                ended = payload.get("retrieved_at_by_month", {}).get(month)
                if not started or not ended:
                    raise ValueError(f"{month} query/retrieval timestamps are missing")
                start_dt, end_dt = datetime.fromisoformat(started), datetime.fromisoformat(ended)
                if start_dt.tzinfo is None or start_dt.utcoffset() is None or end_dt.tzinfo is None or end_dt.utcoffset() is None:
                    raise ValueError(f"{month} query/retrieval timestamps must be timezone-aware")
                if start_dt >= min(stamp for _, stamp, _ in month_pages):
                    raise ValueError(f"{month} query start must precede its first raw-page retrieval")
                if start_dt > min(stamp for _, stamp, _ in month_pages) or end_dt.astimezone(__import__("datetime").timezone.utc) != max(stamp.astimezone(__import__("datetime").timezone.utc) for _, stamp, _ in month_pages):
                    raise ValueError(f"{month} query/retrieval timestamps do not match its raw page run")
                if start_dt >= end_dt:
                    raise ValueError(f"{month} query start must precede its final retrieval timestamp")
        elif any(snapshot.get("fetch_run_id") for _, snapshot in raw_snapshots):
            raise ValueError("Legacy CPI comparison cannot mix run-identified and unlabelled raw pages")
        if legacy:
            # A marker alone must not promote arbitrary partial snapshots into
            # accepted comparison evidence. Preserve the historical artifact
            # only when its bytes and page manifest match the pinned archive.
            archive_path = self.root / "data/archive/cpi_division_comparison_2026_sep_oct_legacy_20261207.json"
            manifest_path = self.root / "data/metadata/source_manifest.json"
            if not archive_path.is_file() or path.read_bytes() != archive_path.read_bytes():
                raise ValueError("Legacy CPI comparison is not byte-identical to the pinned archive")
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            archive_hash = hashlib.sha256(archive_path.read_bytes()).hexdigest()
            archive_entries = [item for item in manifest.get("legacy_archives", [])
                               if item.get("path") == "data/archive/cpi_division_comparison_2026_sep_oct_legacy_20261207.json"]
            if len(archive_entries) != 1 or archive_entries[0].get("sha256") != archive_hash:
                raise ValueError("Legacy CPI archive is not pinned by exactly one matching source-manifest entry")
            archive_payload = json.loads(archive_path.read_text(encoding="utf-8"))
            archive_pages = archive_payload.get("raw_page_files", [])
            declared_pages = payload.get("raw_page_files", [])
            if declared_pages != archive_pages or len(declared_pages) != 14:
                raise ValueError("Legacy CPI comparison must retain the archive's exact 14-page raw manifest")
        observations = payload.get("observations", {})
        month_end_times: dict[str, datetime] = {}
        if run_ids is not None:
            for month in ("September", "October"):
                month_end_times[month] = datetime.fromisoformat(payload["retrieved_at_by_month"][month]).astimezone(timezone.utc)
        for month in ("September", "October"):
            rows = observations.get(month, {})
            if set(rows) != expected_divisions:
                raise ValueError(f"{month} comparison does not contain every official CPI division")
            for division, raw_observation in rows.items():
                observation = Observation.model_validate(raw_observation)
                if observation.base_year != "2024" or observation.source_kind != "live_api_snapshot" or observation.release_status != "unknown":
                    raise ValueError(f"{month} {division} is not a correctly labelled live 2024 observation")
                if observation.month != month or observation.state.casefold() != "all india" or observation.sector.casefold() != "combined":
                    raise ValueError(f"{month} {division} has an unexpected geography, sector or period")
                if observation.source_record_sha256 not in raw_hashes_by_month[month]:
                    raise ValueError(f"{month} {division} does not match a preserved raw API record")
                try:
                    observation_retrieved = datetime.fromisoformat(observation.retrieved_at or "")
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{month} {division} observation retrieved_at must be a valid ISO-8601 timestamp") from exc
                if observation_retrieved.tzinfo is None or observation_retrieved.utcoffset() is None:
                    raise ValueError(f"{month} {division} observation retrieved_at must include a timezone")
                if run_ids is not None and observation_retrieved.astimezone(timezone.utc) != month_end_times[month]:
                    raise ValueError(f"{month} {division} observation retrieved_at must equal the monthly fetch-run completion time")
        changes = payload.get("changes", [])
        if len(changes) != 13 or {row.get("division") for row in changes} != expected_divisions:
            raise ValueError("Division comparison rows do not match official metadata")
        for row in changes:
            source = observations["September"][row["division"]]
            target = observations["October"][row["division"]]
            expected_index_delta = round(float(target["index"]) - float(source["index"]), 2)
            expected_inflation_delta = round(float(target["inflation"]) - float(source["inflation"]), 2)
            if row.get("index_change_points") != expected_index_delta or row.get("inflation_change_percentage_points") != expected_inflation_delta:
                raise ValueError(f"Calculated CPI movement is inconsistent for {row['division']}")
        return payload

    def _validate_record_tool(self, record: dict[str, Any], source_url: str) -> dict[str, Any]:
        normalized = normalise_record(record, source_kind="live_api_snapshot", source_url=source_url)
        return {"valid": True, "observation": normalized.model_dump(mode="json"),
                "release_status_note": "No status field was supplied by the source record; status remains unknown."}

    def _generate_proposal_tool(self, concept: dict[str, Any], relationships: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        incoming = Concept.model_validate(concept)
        current, current_relationships, _ = self._load_ontology()
        current_payload = json.loads(self.ontology_path.read_text(encoding="utf-8"))
        incoming_relationships = [Relationship.model_validate(item) for item in (relationships or [])]
        proposal = propose_metadata_update(
            current, [incoming], current_payload.get("version", "1.0.0"),
            current_relationships=current_relationships,
            incoming_relationships=incoming_relationships,
        )
        return proposal

    def _compare_versions_tool(self, version: str) -> dict[str, Any]:
        version_path = self.root / "ontology/versions" / f"cpi_ontology_{version}.json"
        if not version_path.exists():
            raise FileNotFoundError(f"Stored ontology version {version} does not exist")
        old_payload = json.loads(version_path.read_text(encoding="utf-8"))
        new_payload = json.loads(self.ontology_path.read_text(encoding="utf-8"))
        old = {c["id"]: c for c in old_payload["concepts"]}
        new = {c["id"]: c for c in new_payload["concepts"]}
        return {"from_version": old_payload.get("version", version), "to_version": new_payload.get("version"),
                "added_concepts": sorted(set(new) - set(old)), "removed_concepts": sorted(set(old) - set(new)),
                "changed_concepts": sorted(key for key in set(old) & set(new) if old[key] != new[key])}

    def _validate_relationship_tool(self, relationship: dict[str, Any]) -> dict[str, Any]:
        incoming = Relationship.model_validate(relationship)
        concepts, relationships, evidence = self._load_ontology()
        findings = validate_ontology(concepts, [*relationships, incoming], evidence)
        return {"valid": not findings, "findings": findings, "relationship_id": incoming.id}

    def _run_evaluation_tool(self) -> dict[str, Any]:
        from .agents import EvaluationAgent
        return EvaluationAgent().run(self.root)

    def _build_graph_tool(self) -> dict[str, Any]:
        concepts, relationships, _ = self._load_ontology()
        errors = validate_ontology(concepts, relationships, self._load_ontology()[2])
        if errors:
            raise ValueError("Ontology is invalid: " + "; ".join(errors[:5]))
        graph = build_graph(concepts, relationships)
        export_graph(graph, self.graph_path)
        return {"nodes": graph.number_of_nodes(), "edges": graph.number_of_edges(), "export": str(self.graph_path.relative_to(self.root))}

    def _find_paths_tool(self, source_id: str, target_id: str, max_depth: int = 6, include_hypotheses: bool = False) -> dict[str, Any]:
        graph = self._load_graph()
        node_paths = find_paths(graph, source_id, target_id, max_depth, include_hypotheses)
        paths = edge_specific_paths(graph, node_paths, include_hypotheses=include_hypotheses)
        return {"paths": [{**p, "node_names": [graph.nodes[x]["name"] for x in p["node_ids"]]}
                           for p in paths],
                "include_hypotheses": include_hypotheses}

    def _node_evidence_tool(self, node_id: str) -> dict[str, Any]:
        graph = self._load_graph()
        if node_id not in graph:
            raise KeyError(f"Unknown concept: {node_id}")
        incoming = [{"source": u, **d} for u, _, _, d in graph.in_edges(node_id, keys=True, data=True)]
        outgoing = [{"target": v, **d} for _, v, _, d in graph.out_edges(node_id, keys=True, data=True)]
        return {"concept": graph.nodes[node_id], "incoming": incoming, "outgoing": outgoing}

