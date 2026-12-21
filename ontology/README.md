# CPI Ontology and Evidence Model

## Canonical files

- `cpi_ontology.json` — canonical versioned ontology generated from MoSPI's live 2024 CPI filter metadata. Contains concepts, typed relationships and evidence objects.
- `schema.json` — JSON Schema generated from Pydantic `Concept` and `Relationship` models.
- `relationships.json` — canonical edge list, including evidence references and classifications.
- `versions/cpi_ontology_1.0.0.json` — immutable initial ontology snapshot.
- `approval_audit.json` — created only when a reviewed proposal is approved and published.
- `legacy_compat_cpi_ontology.json` — preserved previous UI ontology representation; not consumed by the current runtime.

## Concept provenance

Each concept has a stable ID, name, definition, type, origin, source references, source-field mapping, parent IDs, synonyms and validation state. `metadata_derived` indicates that the concept comes from the official MoSPI filter catalogue. `manual_domain` identifies explanatory concepts added for the assignment's example. `approved_proposal` is applied only when an explicit reviewer approves and publishes a proposal.

## Relationship policy

`part_of` and `classified_by` are structural relationships derived from metadata; geographic, sector and month dimensions are classification nodes. `statistical_association` is reserved for an actually computed/cited statistical result. `causal_hypothesis` denotes an unverified domain hypothesis. `causal_effect_estimate` is prohibited without a method and evidence. A graph path alone never establishes causation.

Every edge contains a stable ID, endpoints, type, description, structural/statistical/causal classification, evidence references, evidence grade, confidence where measured, observed/inferred status and validation status.

## Candidate evolution and publication boundary

`propose_metadata_update` compares concept IDs and relationship IDs independently. Relationship candidates are also compared by the `(source_id, target_id, relationship_type)` signature so a second identifier cannot disguise an already represented edge. Same-ID definition changes and same-signature/different-ID additions are review conflicts, not automatic updates. A proposal records its base ontology version and concept count; the relationship count is recorded whenever the caller supplied the current relationship collection.

The publisher re-reads the canonical ontology under a process/file lock and rejects non-pending or conflicting proposals, missing proposal IDs, stale version/count baselines, malformed candidate arrays, duplicate concept/relationship IDs, duplicate relationship signatures and relationships that already exist. Each candidate is revalidated through the strict Pydantic model, and the entire resulting ontology is checked against known concepts and the canonical evidence catalogue before any output is staged. Publication requires explicit approval and a non-empty reviewer string. The reviewer string is an acknowledgement only; it is not an authenticated identity.

Publication stages the new canonical ontology, version archive, graph export and approval audit in a unique directory, then replaces the outputs. Caught failures trigger byte restoration in reverse order. If a restoration fails, a recovery journal and verified backups are written for manual recovery. This is exception-safe rollback, not a multi-file crash-atomic database transaction. The canonical ontology remains at **1.0.0** (727 concepts, 725 relationships) in this workspace; this documentation does not imply that a proposal has been approved or published.

`path_evidence` reports exact `MultiDiGraph` edge keys as relationship IDs and includes each edge's evidence references, grade, confidence, observation/inference status, validation status and method. Causal-classified edges and `causal_hypothesis` edges are excluded unless the caller explicitly enables hypotheses. Parallel-edge counts are computed after that filter, and alternative edges are sorted by key for stable exports.

## Rebuild and validate

From the project root:

```powershell
.\.venv\Scripts\python.exe scripts\build_assets.py
.\.venv\Scripts\python.exe -m pytest -q
```

The builder reads `data/metadata/cpi_filter_metadata.json`, validates references/evidence, exports the `MultiDiGraph` and does not silently apply new metadata to a live ontology version. Changes from future metadata must go through a proposal and explicit approval workflow.
