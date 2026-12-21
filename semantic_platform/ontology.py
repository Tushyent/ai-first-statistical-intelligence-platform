from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .models import Concept, Evidence, Relationship, RelationshipType

_PUBLISH_THREAD_LOCK = threading.RLock()


@contextmanager
def _ontology_publish_lock(root: Path):
    """Serialize publication across threads and processes on Windows/POSIX."""
    lock_path = root / "ontology/.publish.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _PUBLISH_THREAD_LOCK, lock_path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def stable_id(prefix: str, value: str) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}:{digest}"


def build_ontology(metadata: dict[str, Any], source_provenance: dict[str, Any] | None = None) -> tuple[list[Concept], list[Relationship], list[Evidence]]:
    source = "https://esankhyiki.mospi.gov.in/layout/swagger_user_cpi.yaml"
    provenance = source_provenance or {}
    evidence = Evidence(
        id="ev:mospi-cpi-filter-metadata", kind="live_metadata",
        source="https://api.mospi.gov.in/api/cpi/getCpiFilterByLevelAndBaseYear?base_year=2024&level=Group",
        locator="data[0] (state, sector, month, division, group, Class, sub_class, item)",
        as_of=provenance.get("as_of"),
        retrieved_at=provenance.get("retrieved_at"),
        sha256=provenance.get("sha256"),
        note="Pinned from data/metadata/cpi_filter_metadata.json; retrieved_at denotes the source-manifest observation time, not a separately preserved metadata-fetch time.",
    )
    concepts: list[Concept] = []
    relationships: list[Relationship] = []
    concept_by_key: dict[str, Concept] = {}

    def add_concept(
        key: str,
        name: str,
        kind: str,
        field: str,
        definition: str,
        parent: str | None = None,
        *,
        origin: str = "metadata_derived",
        source_refs: list[str] | None = None,
        mappings: dict[str, str] | None = None,
    ) -> Concept:
        if key in concept_by_key:
            return concept_by_key[key]
        concept = Concept(
            id=f"cpi:{key}", name=name, definition=definition, concept_type=kind,
            origin=origin, source_refs=source_refs if source_refs is not None else [evidence.id, source],
            mappings=mappings if mappings is not None else {"dataset": "CPI", "field": field},
            parent_ids=[parent] if parent else [],
        )
        concepts.append(concept)
        concept_by_key[key] = concept
        return concept

    def add_edge(source_id: str, target_id: str, rel: RelationshipType, description: str) -> None:
        relationships.append(Relationship(
            id=stable_id("rel", f"{source_id}|{rel}|{target_id}"),
            source_id=source_id, target_id=target_id, relationship_type=rel,
            description=description, classification="structural",
            evidence_refs=[evidence.id], evidence_grade="source_metadata",
            confidence=1.0, observed_or_inferred="observed", validation_status="validated",
        ))

    cpi = add_concept("dataset:cpi:2024", "Consumer Price Index (2024=100)", "dataset", "base_year", "MoSPI CPI dataset using base year 2024=100.")
    general = add_concept("division:0", "CPI (General)", "division", "division", "General CPI aggregate division.", cpi.id)
    add_edge(cpi.id, general.id, RelationshipType.CLASSIFIED_BY, "The CPI dataset exposes the CPI (General) aggregate division.")

    collections = [
        ("state", "state_code", "state_name", "geography", "state", "Geographic coverage of the CPI observation."),
        ("sector", "sector_code", "sector_name", "sector", "sector", "Population sector: Rural, Urban or Combined."),
        ("month", "month_code", "month_name", "month", "month", "Reference month of the CPI observation."),
        ("division", "division_code", "division_name", "division", "division", "Top-level COICOP 2018 consumption division."),
        ("group", "group_code", "group_name", "group", "group", "CPI group nested within a division."),
        ("Class", "class_code", "class_name", "class", "class", "CPI class nested within a group."),
        ("sub_class", "sub_class_code", "sub_class_name", "sub_class", "sub_class", "CPI subclass nested within a class."),
        ("item", "item_code", "item_name", "item", "item", "CPI item nested within a subclass."),
        ("imputation", "imputation_code", "imputation_name", "imputation", "imputation_flag", "Whether the observation is marked as imputed."),
    ]
    parent_key_by_kind = {"group": "division", "Class": "group", "sub_class": "Class", "item": "sub_class"}
    row_lookup: dict[str, dict[str, dict[str, Any]]] = {}
    for collection, code_key, name_key, field, kind, definition in collections:
        row_lookup[collection] = {}
        for row in metadata.get(collection, []):
            code, name = str(row.get(code_key)), str(row.get(name_key))
            key = f"{collection.lower()}:{code}"
            parent = None
            if collection in parent_key_by_kind:
                parent_collection = parent_key_by_kind[collection]
                parent_code_key = {"division": "division_code", "group": "group_code", "Class": "class_code", "sub_class": "sub_class_code"}[parent_collection]
                parent_code = row.get(parent_code_key)
                parent_concept = concept_by_key.get(f"{parent_collection.lower()}:{parent_code}")
                parent = parent_concept.id if parent_concept else None
            concept = add_concept(key, name, kind, field, definition, parent)
            row_lookup[collection][code] = {**row, "_concept_id": concept.id}
            if parent:
                add_edge(parent, concept.id, RelationshipType.PART_OF, f"{name} is part of {parent_collection} {parent_code}.")
            elif collection == "division" and name != "CPI (General)":
                add_edge(cpi.id, concept.id, RelationshipType.CLASSIFIED_BY, f"CPI contains a division classified as {name}.")

    for collection in ("state", "sector", "month", "imputation"):
        for row in row_lookup[collection].values():
            add_edge(cpi.id, row["_concept_id"], RelationshipType.CLASSIFIED_BY, f"CPI metadata defines {row.get('state_name') or row.get('sector_name') or row.get('month_name') or row.get('imputation_name')}.")

    # The example domain chain is explicitly authored as a hypothesis, never as observed CPI fact.
    domain_nodes = [
        ("domain:crude-oil", "Crude oil prices", "domain_indicator", "External crude oil price concept; no series ingested in this prototype."),
        ("domain:fuel", "Fuel costs", "domain_indicator", "Fuel cost concept; related CPI groups exist but do not establish the full chain."),
        ("domain:transport", "Transport costs", "domain_indicator", "Transport cost concept."),
        ("domain:headline-inflation", "Headline inflation", "domain_indicator", "Headline CPI inflation concept."),
    ]
    for key, name, kind, definition in domain_nodes:
        add_concept(
            key, name, kind, "", definition,
            origin="manual_domain",
            source_refs=["ev:assignment-hypothesis"],
            mappings={"domain": "assignment_track_b_example"},
        )
    causal_pairs = [("domain:crude-oil", "domain:fuel"), ("domain:fuel", "domain:transport"), ("domain:transport", "domain:headline-inflation")]
    for left_key, right_key in causal_pairs:
        left, right = concept_by_key[left_key].id, concept_by_key[right_key].id
        relationships.append(Relationship(
            id=stable_id("hyp", f"{left}>{right}"), source_id=left, target_id=right,
            relationship_type=RelationshipType.CAUSAL_HYPOTHESIS,
            description="Illustrative economic transmission hypothesis from the formal assignment; not established by CPI data in this prototype.",
            classification="causal", evidence_refs=["ev:assignment-hypothesis"],
            evidence_grade="unverified_hypothesis", confidence=None,
            observed_or_inferred="hypothesised", validation_status="qualified",
            method="No causal identification method applied; no external crude-oil series ingested.",
        ))
    assignment_evidence = Evidence(
        id="ev:assignment-hypothesis", kind="assignment_domain_hypothesis",
        source="../SSN_Intership_AI_Platform.pdf", locator="page 3, Track B example and CPI causal limitation",
        as_of="2026-12-03", note="The assignment's illustrative chain is represented only as a hypothesis.",
    )
    return concepts, relationships, [evidence, assignment_evidence]


def validate_ontology(concepts: list[Concept], relationships: list[Relationship], evidence: list[Evidence]) -> list[str]:
    errors: list[str] = []
    ids = [c.id for c in concepts]
    if len(ids) != len(set(ids)):
        errors.append("duplicate concept IDs")
    id_set, evidence_set = set(ids), {e.id for e in evidence}
    for concept in concepts:
        for parent in concept.parent_ids:
            if parent not in id_set:
                errors.append(f"{concept.id}: missing parent {parent}")
        known_external_sources = {
            "https://esankhyiki.mospi.gov.in/layout/swagger_user_cpi.yaml",
            "https://api.mospi.gov.in/api/cpi/getCpiFilterByLevelAndBaseYear?base_year=2024&level=Group",
            "manual-review-proposal", "test-fixture",
        }
        missing_sources = set(concept.source_refs) - evidence_set - known_external_sources
        if missing_sources:
            errors.append(f"{concept.id}: missing source evidence reference(s): {', '.join(sorted(missing_sources))}")
    rel_ids = [r.id for r in relationships]
    if len(rel_ids) != len(set(rel_ids)):
        errors.append("duplicate relationship IDs")
    for rel in relationships:
        if rel.source_id not in id_set or rel.target_id not in id_set:
            errors.append(f"{rel.id}: edge references missing concept")
        if not set(rel.evidence_refs).issubset(evidence_set):
            errors.append(f"{rel.id}: missing evidence reference")
        if rel.relationship_type == RelationshipType.CAUSAL_HYPOTHESIS and (
            rel.classification != "causal" or rel.evidence_grade != "unverified_hypothesis"
        ):
            errors.append(f"{rel.id}: causal hypothesis is incorrectly classified")
        if rel.relationship_type == RelationshipType.CAUSAL_EFFECT_ESTIMATE and not rel.method:
            errors.append(f"{rel.id}: causal effect estimate requires a method")
    return errors


def propose_metadata_update(
    current: list[Concept],
    incoming: list[Concept],
    base_version: str = "1.0.0",
    *,
    current_relationships: list[Relationship] | None = None,
    incoming_relationships: list[Relationship] | None = None,
) -> dict[str, Any]:
    """Build a review-only delta for concepts and their typed relationships.

    Existing call sites that propose only concepts remain supported. When
    relationship collections are supplied, edge additions and conflicting
    definitions are reviewed and published under the same approval boundary.
    """
    current_by_id = {c.id: c for c in current}
    additions, conflicts = [], []
    for concept in incoming:
        existing = current_by_id.get(concept.id)
        if not existing:
            additions.append(concept.model_dump(mode="json"))
        elif existing.name != concept.name or existing.definition != concept.definition:
            conflicts.append({"id": concept.id, "existing": existing.model_dump(mode="json"), "incoming": concept.model_dump(mode="json")})
    existing_relationships = current_relationships or []
    proposed_relationships = incoming_relationships or []
    current_by_relationship_id = {item.id: item for item in existing_relationships}
    current_by_edge = {
        (item.source_id, item.target_id, item.relationship_type.value): item
        for item in existing_relationships
    }
    new_relationships: list[dict[str, Any]] = []
    relationship_conflicts: list[dict[str, Any]] = []
    for relationship in proposed_relationships:
        existing = current_by_relationship_id.get(relationship.id)
        same_edge = current_by_edge.get((relationship.source_id, relationship.target_id, relationship.relationship_type.value))
        incoming_payload = relationship.model_dump(mode="json")
        if existing:
            if existing.model_dump(mode="json") != incoming_payload:
                relationship_conflicts.append({
                    "id": relationship.id,
                    "existing": existing.model_dump(mode="json"),
                    "incoming": incoming_payload,
                })
        elif same_edge:
            relationship_conflicts.append({
                "id": relationship.id,
                "existing": same_edge.model_dump(mode="json"),
                "incoming": incoming_payload,
                "reason": "same endpoints and relationship type already exist under a different ID",
            })
        else:
            new_relationships.append(incoming_payload)

    proposal_material = {
        "concepts": [item["id"] for item in additions],
        "relationships": [item["id"] for item in new_relationships],
        "conflicts": [item["id"] for item in conflicts],
        "relationship_conflicts": [item["id"] for item in relationship_conflicts],
    }
    requires_approval = bool(additions or conflicts or new_relationships or relationship_conflicts)
    return {
        "proposal_id": stable_id("proposal", json.dumps(proposal_material, sort_keys=True)),
        "base_concept_count": len(current),
        "base_relationship_count": len(current_relationships) if current_relationships is not None else None,
        "base_version": base_version,
        "new_concepts": additions,
        "conflicts": conflicts,
        "new_relationships": new_relationships,
        "relationship_conflicts": relationship_conflicts,
        "requires_human_approval": requires_approval,
        "status": "pending_review",
    }


def publish_approved_version(current: dict[str, Any], proposal: dict[str, Any], approved: bool) -> dict[str, Any]:
    if not approved:
        raise PermissionError("Ontology proposals require explicit human approval before publication")
    if proposal.get("status") != "pending_review" or proposal.get("conflicts"):
        raise ValueError("Proposal must be pending review and conflict-free")
    updated = dict(current)
    updated["version"] = str(int(str(current.get("version", "1")).split(".")[0]) + 1) + ".0.0"
    updated["concepts"] = list(current.get("concepts", [])) + proposal.get("new_concepts", [])
    updated["change_log"] = list(current.get("change_log", [])) + [{"proposal_id": proposal["proposal_id"], "status": "approved"}]
    return updated


def publish_ontology_update(root: Path, proposal: dict[str, Any], reviewer: str, approved: bool) -> dict[str, Any]:
    with _ontology_publish_lock(root):
        return _publish_ontology_update_locked(root, proposal, reviewer, approved)


def _publish_ontology_update_locked(root: Path, proposal: dict[str, Any], reviewer: str, approved: bool) -> dict[str, Any]:
    """Publish a validated metadata ontology update after explicit human approval."""
    from datetime import datetime, timezone

    if not approved:
        raise PermissionError("Explicit approval is required to publish an ontology update")
    if not reviewer.strip():
        raise ValueError("A reviewer identity is required for the audit record")
    current_path = root / "ontology/cpi_ontology.json"
    current = json.loads(current_path.read_text(encoding="utf-8"))
    if proposal.get("status") != "pending_review" or proposal.get("conflicts") or proposal.get("relationship_conflicts"):
        raise ValueError("Only a conflict-free pending proposal can be published")
    if not isinstance(proposal.get("proposal_id"), str) or not proposal["proposal_id"].strip():
        raise ValueError("Proposal is missing a stable proposal ID")
    if isinstance(proposal.get("base_concept_count"), bool):
        raise ValueError("Proposal has an invalid base concept count")
    try:
        base_concept_count = int(proposal.get("base_concept_count", -1))
    except (TypeError, ValueError) as exc:
        raise ValueError("Proposal has an invalid base concept count") from exc
    if base_concept_count != len(current.get("concepts", [])):
        raise ValueError("Ontology changed since this proposal was created; regenerate and review the proposal")
    if proposal.get("base_relationship_count") is not None:
        if isinstance(proposal["base_relationship_count"], bool):
            raise ValueError("Proposal has an invalid base relationship count")
        try:
            base_relationship_count = int(proposal["base_relationship_count"])
        except (TypeError, ValueError) as exc:
            raise ValueError("Proposal has an invalid base relationship count") from exc
        if base_relationship_count != len(current.get("relationships", [])):
            raise ValueError("Ontology relationships changed since this proposal was created; regenerate and review the proposal")
    if proposal.get("base_version") and proposal["base_version"] != current.get("version"):
        raise ValueError("Ontology version changed since this proposal was created; regenerate and review the proposal")

    existing = {item["id"] for item in current["concepts"]}
    concept_payloads = proposal.get("new_concepts", [])
    relationship_payloads = proposal.get("new_relationships", [])
    if not isinstance(concept_payloads, list) or not isinstance(relationship_payloads, list):
        raise ValueError("Proposal concept and relationship additions must be arrays")
    additions = [Concept.model_validate({**item, "origin": "approved_proposal"}) for item in concept_payloads]
    if len({item.id for item in additions}) != len(additions):
        raise ValueError("Proposal contains duplicate concept IDs")
    if any(item.id in existing for item in additions):
        raise ValueError("Proposal contains a concept that already exists")
    new_concepts = [*current["concepts"], *[item.model_dump(mode="json") for item in additions]]
    all_concepts = [Concept.model_validate(item) for item in new_concepts]
    existing_relationship_ids = {item["id"] for item in current["relationships"]}
    relationship_additions = [Relationship.model_validate(item) for item in relationship_payloads]
    proposed_relationship_ids = [item.id for item in relationship_additions]
    if len(set(proposed_relationship_ids)) != len(proposed_relationship_ids):
        raise ValueError("Proposal contains duplicate relationship IDs")
    if any(item.id in existing_relationship_ids for item in relationship_additions):
        raise ValueError("Proposal contains a relationship that already exists")
    existing_edge_signatures = {
        (item["source_id"], item["target_id"], item["relationship_type"])
        for item in current["relationships"]
    }
    proposed_edge_signatures = [
        (item.source_id, item.target_id, item.relationship_type.value)
        for item in relationship_additions
    ]
    if len(set(proposed_edge_signatures)) != len(proposed_edge_signatures):
        raise ValueError("Proposal contains duplicate relationships for the same endpoints and type")
    if any(signature in existing_edge_signatures for signature in proposed_edge_signatures):
        raise ValueError("Proposal duplicates an existing relationship with the same endpoints and type")
    relationships = [
        *[Relationship.model_validate(item) for item in current["relationships"]],
        *relationship_additions,
    ]
    evidence = [Evidence.model_validate(item) for item in current["evidence"]]
    findings = validate_ontology(all_concepts, relationships, evidence)
    if findings:
        raise ValueError("Proposal failed deterministic validation: " + "; ".join(findings[:5]))

    old_version = str(current.get("version", "1.0.0"))
    parts = old_version.split(".")
    new_version = f"{parts[0]}.{parts[1]}.{int(parts[2]) + 1}"
    now = datetime.now(timezone.utc).isoformat()
    updated = dict(current)
    updated["version"] = new_version
    updated["concepts"] = new_concepts
    updated["relationships"] = [item.model_dump(mode="json") for item in relationships]
    updated["change_log"] = list(current.get("change_log", [])) + [{
        "proposal_id": proposal["proposal_id"], "from_version": old_version, "to_version": new_version,
        "approved_by": reviewer.strip(), "approved_at": now,
        "added_concept_ids": [item.id for item in additions],
        "added_relationship_ids": [item.id for item in relationship_additions], "status": "approved",
    }]

    from .graph import build_graph, export_graph
    graph = build_graph(all_concepts, relationships)
    audit_path = root / "ontology/approval_audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else []
    audit.append({"proposal_id": proposal["proposal_id"], "reviewer": reviewer.strip(), "approved_at": now,
                  "from_version": old_version, "to_version": new_version,
                  "added_concepts": len(additions), "added_relationships": len(relationship_additions)})

    versions_dir = root / "ontology/versions"
    versions_dir.mkdir(parents=True, exist_ok=True)
    archived_old = versions_dir / f"cpi_ontology_{old_version}.json"
    next_path = versions_dir / f"cpi_ontology_{new_version}.json"
    if next_path.exists():
        raise FileExistsError(f"Ontology version archive already exists: {next_path.name}")

    # Use a unique staging directory so concurrent proposals cannot collide.
    # The process/file lock also keeps the read-version-check-write sequence serial.
    graph_path = root / "data/processed/knowledge_graph.json"
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    staging_root = root / "ontology/.staging"
    staging_root.mkdir(parents=True, exist_ok=True)
    stage_dir = Path(tempfile.mkdtemp(prefix=f"publish-{uuid.uuid4().hex}-", dir=staging_root))
    candidate_graph = stage_dir / "knowledge_graph.json"
    candidate_current = stage_dir / "cpi_ontology.json"
    candidate_version = stage_dir / next_path.name
    candidate_audit = stage_dir / "approval_audit.json"
    candidate_archive = stage_dir / archived_old.name
    targets = [current_path, next_path, archived_old, graph_path, audit_path]
    originals = {path: path.read_bytes() if path.exists() else None for path in targets}
    try:
        export_graph(graph, candidate_graph)
        candidate_current.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
        candidate_version.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
        candidate_audit.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        if not archived_old.exists():
            candidate_archive.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(candidate_graph, graph_path)
        os.replace(candidate_version, next_path)
        if not archived_old.exists():
            os.replace(candidate_archive, archived_old)
        os.replace(candidate_audit, audit_path)
        os.replace(candidate_current, current_path)
    except Exception as commit_error:
        # Roll back in reverse commit order and never hide a failed restoration.
        # A recovery journal is written outside the staging directory so it
        # survives the normal staging cleanup when a target cannot be restored.
        rollback_failures: list[dict[str, str]] = []
        for target in reversed(targets):
            content = originals[target]
            try:
                if content is None:
                    target.unlink(missing_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
                    if target.read_bytes() != content:
                        raise OSError("restored bytes did not match the captured original")
            except OSError as rollback_error:
                rollback_failures.append({"target": str(target), "error": repr(rollback_error)})
        if rollback_failures:
            recovery_root = root / "ontology/recovery"
            recovery_root.mkdir(parents=True, exist_ok=True)
            recovery_path = recovery_root / f"publish-rollback-{uuid.uuid4().hex}.json"
            recovery_payload = {
                "status": "manual_recovery_required",
                "commit_error": repr(commit_error),
                "rollback_failures": rollback_failures,
                "restore_files": [],
            }
            for index, (target, content) in enumerate(originals.items()):
                if content is None:
                    continue
                backup = recovery_root / f"{recovery_path.stem}-{index}.bak"
                try:
                    backup.write_bytes(content)
                    if backup.read_bytes() != content:
                        raise OSError("recovery backup verification failed")
                    recovery_payload["restore_files"].append({
                        "target": str(target), "backup": str(backup),
                        "sha256": hashlib.sha256(content).hexdigest(),
                    })
                except OSError as backup_error:
                    rollback_failures.append({"target": str(backup), "error": repr(backup_error)})
            recovery_path.write_text(json.dumps(recovery_payload, indent=2), encoding="utf-8")
            raise RuntimeError(
                f"Ontology publication failed ({commit_error!r}) and rollback was incomplete; "
                f"recovery journal: {recovery_path}; failures: {rollback_failures}"
            ) from commit_error
        raise
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)
        try:
            staging_root.rmdir()
        except OSError:
            pass
    return {"status": "published", "from_version": old_version, "to_version": new_version,
            "added_concept_ids": [item.id for item in additions],
            "added_relationship_ids": [item.id for item in relationship_additions],
            "approved_by": reviewer.strip(),
            "approval_audit": str(audit_path.relative_to(root)).replace("\\", "/")}


def save_ontology(path: Path, concepts: list[Concept], relationships: list[Relationship], evidence: list[Evidence]) -> None:
    errors = validate_ontology(concepts, relationships, evidence)
    if errors:
        raise ValueError("Ontology validation failed: " + "; ".join(errors))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "version": "1.0.0", "base_year": 2024,
        "concepts": [c.model_dump(mode="json") for c in concepts],
        "relationships": [r.model_dump(mode="json") for r in relationships],
        "evidence": [e.model_dump(mode="json") for e in evidence],
    }, ensure_ascii=False, indent=2), encoding="utf-8")

