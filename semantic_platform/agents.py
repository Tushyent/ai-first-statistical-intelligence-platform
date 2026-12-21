from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Any, Callable

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .models import AgentRun, AlternativePathSummary, ToolCall
from .tools import ToolRegistry

logger = logging.getLogger(__name__)


class QuestionIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: str = Field(pattern=r"^(structural_path|causal_hypothesis_path|period_comparison|unknown)$")
    source_id: str
    target_id: str
    include_hypotheses: bool = False

    @model_validator(mode="after")
    def validate_intent_shape(self):
        if self.intent == "unknown" and (self.source_id or self.target_id or self.include_hypotheses):
            raise ValueError("Unknown intent must not contain concept IDs or hypotheses")
        if self.intent == "period_comparison" and (self.source_id or self.target_id or self.include_hypotheses):
            raise ValueError("Period comparison intent does not use graph concept IDs")
        if self.intent not in {"unknown", "period_comparison"} and (not self.source_id or not self.target_id):
            raise ValueError("Supported intent requires both source and target IDs")
        if self.intent == "causal_hypothesis_path" and not self.include_hypotheses:
            raise ValueError("Causal intent must explicitly include hypothesis edges")
        if self.intent == "structural_path" and self.include_hypotheses:
            raise ValueError("Structural intent cannot enable causal hypothesis edges")
        return self


class DeterministicModelRouter:
    """Configurable semantic router. Model output only selects candidate concepts; tools validate reality."""

    def __init__(self, provider: str | None = None, model: str | None = None, timeout: float = 20.0):
        self.requested_provider = (provider or os.getenv("INTELLIGENCE_MODEL_PROVIDER", "deterministic")).strip().lower()
        self.model = model or os.getenv("GEMINI_MODEL", "gemini-4-argon")
        self.timeout = timeout
        self.api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_GENERATIVE_AI_API_KEY") or ""
        self.provider = "deterministic"
        self.mode = "deterministic"
        self.fallback_reason: str | None = None
        if self.requested_provider == "gemini" and self.api_key:
            self.provider = "gemini"
            self.mode = "model_assisted_interpretation"
        elif self.requested_provider == "gemini":
            self.fallback_reason = "Gemini provider requested but no GEMINI_API_KEY is configured"
            self.mode = "deterministic_fallback"
        elif self.requested_provider not in {"deterministic", "local", ""}:
            self.fallback_reason = f"Unsupported model provider {self.requested_provider!r}; deterministic mode selected"
            self.mode = "deterministic_fallback"

    def _deterministic_intent(self, question: str, available_ids: set[str], concept_names: dict[str, str] | None = None) -> QuestionIntent:
        text = question.casefold()
        if not text.strip():
            return QuestionIntent(intent="unknown", source_id="", target_id="")
        mentions_cpi = any(term in text for term in ("cpi", "inflation", "price index", "consumer price"))
        comparison_period = (("september" in text and "october" in text)
                            or "month-on-month" in text or "month on month" in text
                            or ("october" in text and "2026" in text and mentions_cpi))
        mentions_external_driver = any(term in text for term in ("crude", "oil", "fuel", "petrol", "diesel"))
        if comparison_period and mentions_cpi and not mentions_external_driver:
            return QuestionIntent(intent="period_comparison", source_id="", target_id="")
        causal_terms = ("cause", "caused", "causal", "effect", "affect", "impact", "influence", "why did", "why has", "due to")
        causal = any(term in text for term in causal_terms) or ("trace" in text and any(term in text for term in ("crude", "oil", "fuel")))
        if causal:
            mentions_crude_or_fuel = any(term in text for term in ("crude", "oil", "fuel", "petrol", "diesel"))
            mentions_cpi = any(term in text for term in ("cpi", "inflation", "price index", "consumer price"))
            source, target = "cpi:domain:crude-oil", "cpi:domain:headline-inflation"
            if mentions_crude_or_fuel and mentions_cpi and source in available_ids and target in available_ids:
                return QuestionIntent(intent="causal_hypothesis_path", source_id=source, target_id=target, include_hypotheses=True)
            return QuestionIntent(intent="unknown", source_id="", target_id="")
        relationship_terms = ("relationship between", "relationship of", "which relationship", "relationship links", "relationship link", "correlation", "associated with", "association between", "linked to")
        if any(term in text for term in relationship_terms):
            return QuestionIntent(intent="unknown", source_id="", target_id="")
        # A generic category mention can refer to either a division or a
        # lower hierarchy level. Do not silently map it to CPI General.
        generic_ambiguous_terms = ("housing", "health", "education", "restaurants", "communication", "recreation", "miscellaneous")
        if any(term in text for term in generic_ambiguous_terms) and not any(term in text for term in ("division", "group", "class", "item", "hierarchy", "metadata")):
            return QuestionIntent(intent="unknown", source_id="", target_id="")
        if any(term in text for term in ("unemployment", "gdp", "rain", "mars", "exchange rate", "interest rate")):
            return QuestionIntent(intent="unknown", source_id="", target_id="")
        state_concepts = {concept_name.casefold(): concept_id for concept_id, concept_name in (concept_names or {}).items()
                          if concept_id.startswith("cpi:state:")}
        state_names = set(state_concepts) or {"andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh", "goa", "gujarat", "haryana", "himachal pradesh", "jharkhand", "karnataka", "kerala", "madhya pradesh", "maharashtra", "manipur", "meghalaya", "mizoram", "nagaland", "odisha", "punjab", "rajasthan", "sikkim", "tamil nadu", "telangana", "tripura", "uttar pradesh", "uttarakhand", "west bengal", "delhi", "jammu and kashmir", "ladakh"}
        named_states = [name for name in state_names if name in text]
        if "state" in text and not named_states:
            return QuestionIntent(intent="unknown", source_id="", target_id="")
        if "food" in text:
            source, target = "cpi:dataset:cpi:2024", "cpi:division:1"
        elif named_states:
            target = state_concepts.get(named_states[0]) or ("cpi:state:31" if named_states[0] == "tamil nadu" else None)
            if not target or target not in available_ids:
                return QuestionIntent(intent="unknown", source_id="", target_id="")
            source = "cpi:dataset:cpi:2024"
        elif any(term in text for term in ("cpi", "inflation", "price index", "general", "consumer price")):
            source, target = "cpi:dataset:cpi:2024", "cpi:division:0"
        else:
            return QuestionIntent(intent="unknown", source_id="", target_id="")
        if source in available_ids and target in available_ids:
            return QuestionIntent(intent="structural_path", source_id=source, target_id=target)
        return QuestionIntent(intent="unknown", source_id=source, target_id=target)

    def _gemini_intent(self, question: str, available_ids: set[str]) -> QuestionIntent:
        allowed = sorted(available_ids)
        prompt = (
            "You route a question to a small statistical CPI ontology. Return JSON only with fields: "
            "intent (structural_path, causal_hypothesis_path, period_comparison, unknown), source_id, target_id, include_hypotheses. "
            "Use only IDs in the supplied allowlist. For causal questions choose the assignment's crude-oil to headline-inflation path "
            "and set include_hypotheses true. For a CPI question explicitly comparing September and October 2026, use period_comparison with empty source_id and target_id. "
            "Never claim a cause; this is routing only. For an unsupported target return unknown.\n"
            f"ALLOWED_IDS={json.dumps(allowed)}\nQUESTION_DATA={json.dumps(question, ensure_ascii=False)}"
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        response = httpx.post(url, headers={"x-goog-api-key": self.api_key}, json={
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 256, "responseMimeType": "application/json"},
        }, timeout=self.timeout)
        response.raise_for_status()
        payload = response.json()
        candidate_text = payload["candidates"][0]["content"]["parts"][0]["text"]
        intent = QuestionIntent.model_validate(json.loads(candidate_text))
        if intent.intent not in {"unknown", "period_comparison"} and (intent.source_id not in available_ids or intent.target_id not in available_ids):
            raise ValueError("Model returned a concept ID outside the current ontology allowlist")
        return intent

    def classify(self, question: str, available_ids: set[str], concept_names: dict[str, str] | None = None) -> QuestionIntent:
        if self.provider == "gemini":
            try:
                return self._gemini_intent(question, available_ids)
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, ValidationError) as exc:
                logger.warning("Gemini intent interpretation failed; using deterministic routing (%s)", type(exc).__name__)
                self.mode = "deterministic_fallback"
                self.fallback_reason = f"Gemini interpretation failed: {type(exc).__name__}"
        return self._deterministic_intent(question, available_ids, concept_names)


class MetadataDiscoveryAgent:
    """Discovers current dimensions from the pinned official MoSPI metadata response."""

    def run(self, invoke: Callable[[str, dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        metadata = invoke("fetch_cpi_metadata", {})
        schema = invoke("inspect_dataset_schema", {})
        return {"metadata": metadata, "schema": schema}


class OntologyBuilderAgent:
    """Builds a metadata-derived ontology candidate and checks it without publishing."""

    def run(self, invoke: Callable[[str, dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        return invoke("generate_ontology_candidate", {})


class GraphValidationAgent:
    """Validates the ontology and builds the graph only after deterministic checks pass."""

    def run(self, invoke: Callable[[str, dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        validation = invoke("validate_ontology", {})
        if validation["errors"]:
            raise ValueError("Ontology validation failed: " + "; ".join(validation["errors"][:5]))
        graph = invoke("build_knowledge_graph", {})
        return {"validation": validation, "graph": graph}


class EvaluationAgent:
    """Runs the labelled deterministic acceptance set through typed tools."""

    def run(self, root: Path) -> dict[str, Any]:
        from .evaluation import run_golden_evaluation
        return run_golden_evaluation(root)


class CpiMovementAnalysisAgent:
    """Validates a descriptive CPI period comparison; never infers causal contributions."""

    def run(self, invoke: Callable[[str, dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        result = invoke("compare_cpi_periods", {})
        if result.get("base_year") != 2024 or result.get("division_count") != 13:
            raise ValueError("CPI comparison does not contain the expected base year and 13 official divisions")
        changes = result.get("changes")
        if not isinstance(changes, list) or len(changes) != 13:
            raise ValueError("CPI comparison is missing one or more division rows")
        headline = next((row for row in changes if row.get("division") == "CPI (General)"), None)
        if not headline or headline.get("september", {}).get("observation_id") is None or headline.get("october", {}).get("observation_id") is None:
            raise ValueError("CPI headline comparison lacks source observation identifiers")
        if any(not row.get("september", {}).get("source_record_sha256") or not row.get("october", {}).get("source_record_sha256") for row in changes):
            raise ValueError("A division comparison row lacks raw-record fingerprints")
        result["headline_change"] = headline
        result["positive_inflation_changes"] = sorted(
            [row for row in changes if row["division"] != "CPI (General)" and row["inflation_change_percentage_points"] > 0],
            key=lambda row: row["inflation_change_percentage_points"], reverse=True,
        )
        return result


class WorkflowPlannerAgent:
    """Choose a bounded workflow from the resolved intent and evidence policy."""

    def run(self, intent: QuestionIntent) -> list[str]:
        steps = [
            "Discover the available CPI metadata and source schema.",
            "Build and validate a candidate ontology from the discovered MoSPI metadata without publishing it.",
            "Resolve the question to existing ontology concepts.",
        ]
        if intent.intent == "unknown":
            return [*steps, "Refuse the unsupported or ambiguous question without graph traversal."]
        if intent.intent == "period_comparison":
            return [*steps, "Load the two live CPI division snapshots for September and October 2026.",
                    "Validate the headline and division observations and calculate descriptive changes.",
                    "Report observed co-movements; do not call them weighted contributions or causal drivers."]
        if intent.intent == "causal_hypothesis_path":
            return [*steps, "Validate the canonical ontology and rebuild the graph.",
                    "Traverse the explicitly requested causal-hypothesis edges.",
                    "Inspect every node and edge evidence reference.",
                    "Qualify the result as a hypothesis; do not state an empirical causal effect."]
        return [*steps, "Validate the canonical ontology and rebuild the graph.",
                "Traverse structural paths with causal hypotheses excluded.",
                "Inspect every node and edge evidence reference.",
                "Answer with the structural relationship and its evidence boundary."]


class GraphTraversalAgent:
    """Orchestrates plan → tool use → inspection → validation → bounded recovery → response."""

    def __init__(self, registry: ToolRegistry, router: DeterministicModelRouter | None = None):
        self.registry = registry
        self.router = router or DeterministicModelRouter()
        self.metadata_agent = MetadataDiscoveryAgent()
        self.ontology_builder_agent = OntologyBuilderAgent()
        self.validation_agent = GraphValidationAgent()
        self.planner_agent = WorkflowPlannerAgent()
        self.movement_agent = CpiMovementAnalysisAgent()

    @staticmethod
    def _validate_path_payload(path: dict[str, Any], source_id: str, target_id: str,
                               include_hypotheses: bool, evidence_ids: set[str]) -> tuple[bool, str, list[str], list[str]]:
        if not isinstance(path, dict):
            return False, "Path candidate is not an object", [], []
        node_ids = path.get("node_ids")
        node_names = path.get("node_names")
        edges = path.get("edges")
        if not isinstance(node_ids, list) or len(node_ids) < 2 or node_ids[0] != source_id or node_ids[-1] != target_id:
            return False, "Path endpoints or node list do not match the requested traversal", [], []
        if not isinstance(node_names, list) or len(node_names) != len(node_ids) or not all(isinstance(name, str) and name for name in node_names):
            return False, "Path node labels are missing or inconsistent", [], []
        if not isinstance(edges, list):
            return False, "Path edge evidence is not a list", [], []
        if len(edges) != len(node_ids) - 1:
            return False, "Path must contain exactly one relationship edge per hop", [], []
        refs: set[str] = set()
        classifications: set[str] = set()
        seen_edge_ids: set[str] = set()
        for hop_index, (left, right, edge) in enumerate(zip(node_ids, node_ids[1:], edges), start=1):
            edge_id = edge.get("id")
            edge_refs = edge.get("evidence_refs")
            if not isinstance(edge_id, str) or not edge_id or edge_id in seen_edge_ids:
                return False, f"Hop {hop_index} has a missing or duplicate relationship ID", [], []
            if str(edge.get("edge_key", "")) != edge_id:
                return False, f"Relationship {edge_id} key does not match its stable ID", [], []
            seen_edge_ids.add(edge_id)
            if edge.get("source") != left or edge.get("target") != right:
                return False, f"Relationship {edge_id} endpoints do not match hop {left} → {right}", [], []
            if not isinstance(edge_refs, list) or not edge_refs or not set(edge_refs).issubset(evidence_ids):
                return False, f"Edge {edge_id} has missing or unknown evidence references", [], []
            relationship_type = edge.get("relationship_type")
            classification = edge.get("classification")
            if relationship_type == "causal_hypothesis" and classification != "causal":
                return False, f"Causal hypothesis edge {edge_id} has an inconsistent classification", [], []
            if not include_hypotheses and (relationship_type == "causal_hypothesis" or classification == "causal"):
                return False, "A causal edge appeared in a structural-only traversal", [], []
            if classification not in {"structural", "statistical", "causal"}:
                return False, f"Relationship {edge_id} has an unknown classification", [], []
            refs.update(edge_refs)
            classifications.add(classification)
        return True, "validated", sorted(refs), sorted(classifications)

    def _validate_candidate_path(
        self,
        path: dict[str, Any],
        source_id: str,
        target_id: str,
        include_hypotheses: bool,
        evidence_ids: set[str],
        relationships_by_id: dict[str, dict[str, Any]],
        invoke: Callable[..., dict[str, Any] | None],
    ) -> tuple[bool, str, list[str], list[str]]:
        """Validate one candidate path end-to-end without sharing evidence with another path."""
        path_valid, path_error, evidence_refs, classifications = self._validate_path_payload(
            path, source_id, target_id, include_hypotheses, evidence_ids,
        )
        if not path_valid:
            return False, path_error, [], []

        for edge in path["edges"]:
            canonical_edge = relationships_by_id.get(edge["id"])
            if canonical_edge is None:
                return False, f"Relationship {edge['id']} is not present in the canonical ontology", [], []
            expected = {key: canonical_edge.get(key) for key in (
                "source_id", "target_id", "relationship_type", "classification",
                "description", "evidence_refs", "evidence_grade", "validation_status", "method",
            )}
            expected["source"], expected["target"] = expected.pop("source_id"), expected.pop("target_id")
            actual = {key: edge.get(key) for key in expected}
            if actual != expected:
                return False, f"Relationship {edge['id']} does not match the canonical ontology contract", [], []

        for node_id in path["node_ids"]:
            node_result = invoke("get_node_evidence", {"node_id": node_id}, allow_failure=True)
            if (node_result is None or not isinstance(node_result.get("concept"), dict)
                    or node_result["concept"].get("id") != node_id):
                return False, f"Node evidence for {node_id} is missing or does not match the requested concept", [], []
            concept_refs = set(node_result["concept"].get("source_refs", []))
            if not (concept_refs & evidence_ids):
                return False, f"Node {node_id} has no evidence-catalogue reference", [], []
        return True, "validated", evidence_refs, classifications

    def run(self, question: str) -> AgentRun:
        question = question.strip()
        if not question:
            return AgentRun(
                id=f"run-{uuid.uuid4().hex[:10]}", question="", plan=["Check whether a question was supplied"],
                tool_calls=[], answer="Please enter a CPI concept, geography, period or relationship to inspect.",
                evidence_refs=[], relationship_classifications=[], validation="refused_unmapped_question",
                mode=self.router.mode, provider=self.router.provider,
                model_name=self.router.model if self.router.provider == "gemini" else "deterministic-router",
                state_history=["START", "EMPTY_INPUT_REFUSED"], decision="refuse",
            )
        plan: list[str] = [
            "Discover the available CPI metadata and source schema.",
            "Build and validate a candidate ontology from the discovered MoSPI metadata without publishing it.",
        ]
        calls: list[ToolCall] = []
        state_history = ["RECEIVED", "PLANNED"]

        def invoke(name: str, inputs: dict[str, Any], allow_failure: bool = False) -> dict[str, Any] | None:
            started = time.perf_counter()
            result = self.registry.invoke(name, inputs)
            duration = (time.perf_counter() - started) * 1000
            summary = json.dumps(result.data, ensure_ascii=False, default=str)[:260] if result.ok else (result.error or "failed")[:260]
            calls.append(ToolCall(name=name, inputs=inputs, output_summary=summary,
                                  status="success" if result.ok else "failed", duration_ms=duration))
            state_history.append("TOOL_EXECUTED" if result.ok else "TOOL_FAILED")
            if not result.ok and not allow_failure:
                raise RuntimeError(f"Tool {name} failed: {result.error}")
            return result.data if result.ok else None

        self.metadata_agent.run(invoke)
        ontology_candidate = self.ontology_builder_agent.run(invoke)
        state_history.append("ONTOLOGY_CANDIDATE_BUILT")
        if not ontology_candidate.get("valid") or not ontology_candidate.get("in_sync"):
            state_history.append("QUALIFIED")
            return AgentRun(id=f"run-{uuid.uuid4().hex[:10]}", question=question, plan=plan, tool_calls=calls,
                answer="The current metadata snapshot produces an ontology candidate that is invalid or differs from the published ontology. I have not changed the published ontology or graph; human review and a versioned approval are required before using the changed candidate.",
                evidence_refs=[], relationship_classifications=[], validation="qualified_ontology_out_of_sync",
                mode=self.router.mode, provider=self.router.provider, model_name=self.router.model if self.router.provider == "gemini" else "deterministic-router",
                state_history=state_history, decision="clarify")
        concepts, _, _ = self.registry._load_ontology()
        classification = self.router.classify(question, {concept.id for concept in concepts},
                                              {concept.id: concept.name for concept in concepts})
        plan = self.planner_agent.run(classification)
        state_history.append("INTENT_RESOLVED")

        if classification.intent == "unknown":
            ambiguous = any(term in question.casefold() for term in (
                "housing", "health", "education", "restaurants", "communication", "recreation", "miscellaneous",
                "relationship between", "correlation", "associated with", "association between", "linked to",
                "which", "what about", "tell me about",
            ))
            decision = "clarify" if ambiguous else "refuse"
            state_history.append("CLARIFICATION_REQUIRED" if ambiguous else "REFUSED")
            answer = (
                "I need one more detail to identify the intended CPI concept. Specify whether you mean a division, group, class or item, and name the geography/period if relevant."
                if ambiguous else
                "I could not map the question to a supported CPI concept path. Please name a CPI dimension, geography or relationship to inspect."
            )
            return AgentRun(id=f"run-{uuid.uuid4().hex[:10]}", question=question, plan=plan, tool_calls=calls,
                answer=answer, evidence_refs=[], relationship_classifications=[], validation="clarification_required" if ambiguous else "refused_unmapped_question",
                mode=self.router.mode, provider=self.router.provider, model_name=self.router.model if self.router.provider == "gemini" else "deterministic-router",
                state_history=state_history, decision=decision)

        if classification.intent == "period_comparison":
            comparison = self.movement_agent.run(invoke)
            headline = comparison["headline_change"]
            top_changes = comparison["positive_inflation_changes"][:3]
            from_index = headline["september"]["index"]
            to_index = headline["october"]["index"]
            from_inflation = headline["september"]["inflation"]
            to_inflation = headline["october"]["inflation"]
            driver_text = "; ".join(
                f"{row['division']} ({row['inflation_change_percentage_points']:+.2f} percentage points)"
                for row in top_changes
            ) or "no positive division inflation-rate changes"
            answer = (
                f"For All India / Combined CPI (General), the index moved from {from_index:.2f} in September 2026 "
                f"to {to_index:.2f} in October 2026 ({to_index - from_index:+.2f} index points). "
                f"The reported inflation rate moved from {from_inflation:.2f}% to {to_inflation:.2f}% "
                f"({to_inflation - from_inflation:+.2f} percentage points). The largest positive observed "
                f"division-level inflation-rate changes were: {driver_text}. These are descriptive co-movements, "
                "not weighted contributions to headline CPI. Without expenditure weights and an official "
                "contribution decomposition, the available data cannot attribute the headline movement to "
                "these divisions; it also does not establish causation."
            )
            state_history.extend(["COMPARISON_VALIDATED", "EVIDENCE_INSPECTED", "ANSWERED"])
            refs = [headline["september"]["observation_id"], headline["october"]["observation_id"],
                    headline["september"]["source_record_sha256"], headline["october"]["source_record_sha256"],
                    "data/processed/cpi_division_comparison_2026_sep_oct_live.json"]
            return AgentRun(id=f"run-{uuid.uuid4().hex[:10]}", question=question, plan=plan, tool_calls=calls,
                answer=answer, evidence_refs=refs, relationship_classifications=["descriptive_comparison"],
                validation="descriptive_comparison_only", mode=self.router.mode, provider=self.router.provider,
                model_name=self.router.model if self.router.provider == "gemini" else "deterministic-router",
                state_history=state_history, decision="answer", path_node_ids=["cpi:division:0"])

        self.validation_agent.run(invoke)
        state_history.append("VALIDATED")

        path_input = {"source_id": classification.source_id, "target_id": classification.target_id,
                      "max_depth": 6, "include_hypotheses": classification.include_hypotheses}
        path_data = invoke("find_graph_paths", path_input, allow_failure=True)
        if path_data is None:
            # Recovery is restricted to a deterministic graph rebuild followed by one bounded retry.
            state_history.append("RECOVERY")
            invoke("build_knowledge_graph", {})
            path_data = invoke("find_graph_paths", path_input, allow_failure=True)

        refs: list[str] = []
        classifications: list[str] = []
        path_node_ids: list[str] = []
        path_relationship_ids: list[str] = []
        alternative_path_summaries: list[AlternativePathSummary] = []
        alternative_paths_count = 0

        if not path_data or not path_data.get("paths"):
            state_history.append("REFUSED")
            answer = "The current CPI ontology contains no validated path for this question. I cannot infer a relationship from missing graph evidence."
            refs: list[str] = []
            classifications: list[str] = []
            validation = "qualified_no_path"
            decision = "refuse"
        else:
            candidate_paths = path_data["paths"]
            alternative_paths_count = max(0, len(candidate_paths) - 1)
            _, _, evidence_catalog = self.registry._load_ontology()
            evidence_ids = {item.id for item in evidence_catalog}
            canonical_payload = json.loads(self.registry.ontology_path.read_text(encoding="utf-8"))
            relationships_by_id = {item["id"]: item for item in canonical_payload.get("relationships", [])}
            selected_path: dict[str, Any] | None = None
            selected_evidence_refs: list[str] = []
            selected_classifications: list[str] = []
            first_validation_error = "No candidate path passed canonical evidence validation"
            # Inspect every bounded path in deterministic tool order. The first
            # valid path becomes primary; all other valid paths stay separate.
            for candidate in candidate_paths:
                candidate_valid, candidate_error, candidate_refs, candidate_classifications = self._validate_candidate_path(
                    candidate, classification.source_id, classification.target_id,
                    classification.include_hypotheses, evidence_ids, relationships_by_id, invoke,
                )
                if not candidate_valid:
                    if first_validation_error == "No candidate path passed canonical evidence validation":
                        first_validation_error = candidate_error
                    continue
                if selected_path is None:
                    selected_path = candidate
                    selected_evidence_refs = candidate_refs
                    selected_classifications = candidate_classifications
                else:
                    alternative_path_summaries.append(AlternativePathSummary(
                        node_names=candidate["node_names"],
                        relationship_ids=[edge["id"] for edge in candidate["edges"]],
                        relationship_types=[edge["relationship_type"] for edge in candidate["edges"]],
                        classifications=candidate_classifications,
                        evidence_refs=candidate_refs,
                    ))

            path_valid = selected_path is not None
            if not path_valid:
                state_history.append("EVIDENCE_INVALID")
                answer = "Candidate graph paths were returned, but none passed independent node/edge evidence validation. I cannot present them as validated relationships. " + first_validation_error
                refs = []
                classifications = []
                validation = "qualified_invalid_evidence"
                decision = "refuse"
                state_history.append("QUALIFIED")
            else:
                path = selected_path
                refs = selected_evidence_refs
                classifications = selected_classifications
                path_node_ids = list(path["node_ids"])
                path_relationship_ids = [edge["id"] for edge in path["edges"]]
            if path_valid and (classification.intent == "causal_hypothesis_path" or "causal" in classifications):
                answer = ("The graph contains the crude oil → fuel → transport → headline inflation pathway as a **causal hypothesis** from the assignment example. "
                          "It is not an empirically established causal result: this prototype has not ingested aligned crude-oil or fuel-price series and has not run a causal identification method. "
                          "The path is useful for structuring an investigation, but it does not show that crude oil caused the observed CPI movement.")
                validation = "qualified_hypothesis_only"
                decision = "answer"
                state_history.append("EVIDENCE_INSPECTED")
                state_history.append("ANSWERED")
            elif path_valid:
                answer = (f"The CPI metadata graph connects **{path['node_names'][0]}** to **{path['node_names'][-1]}** through a source-metadata classification path. "
                          "This describes the CPI dataset structure; it is not a causal explanation of a price movement.")
                validation = "validated_structural_path"
                decision = "answer"
                state_history.append("EVIDENCE_INSPECTED")
                state_history.append("ANSWERED")

        return AgentRun(
            id=f"run-{uuid.uuid4().hex[:10]}", question=question, plan=plan, tool_calls=calls,
            answer=answer, evidence_refs=refs, relationship_classifications=classifications,
            validation=validation, mode=self.router.mode, provider=self.router.provider,
            model_name=self.router.model if self.router.provider == "gemini" else "deterministic-router",
            state_history=state_history,
            alternative_paths_count=alternative_paths_count,
            alternative_path_summaries=alternative_path_summaries,
            decision=decision,
            path_node_ids=path_node_ids,
            path_relationship_ids=path_relationship_ids,
        )

