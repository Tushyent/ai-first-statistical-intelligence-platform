from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Origin(StrEnum):
    METADATA_DERIVED = "metadata_derived"
    MANUAL_DOMAIN = "manual_domain"
    APPROVED_PROPOSAL = "approved_proposal"


class RelationshipType(StrEnum):
    PART_OF = "part_of"
    CLASSIFIED_BY = "classified_by"
    LOCATED_IN = "located_in"
    OBSERVED_FOR_PERIOD = "observed_for_period"
    HAS_MEASURE = "has_measure"
    STATISTICAL_ASSOCIATION = "statistical_association"
    CAUSAL_HYPOTHESIS = "causal_hypothesis"
    CAUSAL_EFFECT_ESTIMATE = "causal_effect_estimate"


class Concept(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    concept_type: str = Field(min_length=1)
    origin: Origin
    source_refs: list[str] = Field(default_factory=list)
    mappings: dict[str, str] = Field(default_factory=dict)
    parent_ids: list[str] = Field(default_factory=list)
    synonyms: list[str] = Field(default_factory=list)
    validation_status: str = "validated"


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    source: str
    locator: str
    retrieved_at: str | None = None
    as_of: str | None = None
    sha256: str | None = None
    note: str | None = None


class Relationship(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source_id: str
    target_id: str
    relationship_type: RelationshipType
    description: str
    classification: str
    evidence_refs: list[str] = Field(min_length=1)
    evidence_grade: str
    confidence: float | None = Field(default=None, ge=0, le=1)
    observed_or_inferred: str
    validation_status: str = "validated"
    method: str | None = None

    @field_validator("classification")
    @classmethod
    def validate_classification(cls, value: str) -> str:
        if value not in {"structural", "statistical", "causal"}:
            raise ValueError("classification must be structural, statistical or causal")
        return value


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    base_year: str = "2024"
    series: str
    year: int
    month: str
    state: str
    sector: str
    division: str
    group: str | None = None
    class_name: str | None = None
    sub_class: str | None = None
    item: str | None = None
    imputation: str | None = None
    index: float | None = None
    inflation: float | None = None
    release_status: str = "unknown"
    source_kind: str
    source_url: str
    retrieved_at: str | None = None
    source_record_sha256: str | None = None

    @field_validator("base_year")
    @classmethod
    def current_base_only(cls, value: str) -> str:
        if value != "2024":
            raise ValueError("This prototype only accepts CPI base year 2024")
        return value

    @field_validator("release_status")
    @classmethod
    def validate_release_status(cls, value: str) -> str:
        if value not in {"provisional", "final", "unknown"}:
            raise ValueError("Invalid release status")
        return value


class ToolCall(BaseModel):
    name: str
    inputs: dict[str, Any]
    output_summary: str
    status: str
    duration_ms: float


class AlternativePathSummary(BaseModel):
    """One independently validated edge-specific graph alternative."""

    node_names: list[str]
    relationship_ids: list[str]
    relationship_types: list[str]
    classifications: list[str]
    evidence_refs: list[str]


class AgentRun(BaseModel):
    id: str
    question: str
    plan: list[str]
    tool_calls: list[ToolCall]
    answer: str
    evidence_refs: list[str]
    relationship_classifications: list[str]
    validation: str
    mode: str
    provider: str = "deterministic"
    model_name: str = "deterministic-router"
    state_history: list[str] = Field(default_factory=list)
    alternative_paths_count: int = 0
    alternative_path_summaries: list[AlternativePathSummary] = Field(default_factory=list)
    decision: str = "answer"
    path_node_ids: list[str] = Field(default_factory=list)
    path_relationship_ids: list[str] = Field(default_factory=list)
    benchmark_result: dict[str, Any] | None = None

