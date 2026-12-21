from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .agents import GraphTraversalAgent
from .tools import ToolRegistry


GOLDEN_CASES = [
    {
        "id": "G01", "question": "Show the CPI General metadata hierarchy",
        "expected_validation": "validated_structural_path", "expected_decision": "answer",
        "expected_concepts": ["cpi:dataset:cpi:2024", "cpi:division:0"],
        "expected_path": ["cpi:dataset:cpi:2024", "cpi:division:0"],
        "expected_relationship_types": ["classified_by"],
        "expected_evidence_refs": ["ev:mospi-cpi-filter-metadata"],
        "expected_classification": "structural",
    },
    {
        "id": "G02", "question": "Show the Food and beverages hierarchy",
        "expected_validation": "validated_structural_path", "expected_decision": "answer",
        "expected_concepts": ["cpi:dataset:cpi:2024", "cpi:division:1"],
        "expected_path": ["cpi:dataset:cpi:2024", "cpi:division:1"],
        "expected_relationship_types": ["classified_by"],
        "expected_evidence_refs": ["ev:mospi-cpi-filter-metadata"],
        "expected_classification": "structural",
    },
    {
        "id": "G03", "question": "Show the Tamil Nadu CPI geography metadata",
        "expected_validation": "validated_structural_path", "expected_decision": "answer",
        "expected_concepts": ["cpi:dataset:cpi:2024", "cpi:state:31"],
        "expected_path": ["cpi:dataset:cpi:2024", "cpi:state:31"],
        "expected_relationship_types": ["classified_by"],
        "expected_evidence_refs": ["ev:mospi-cpi-filter-metadata"],
        "expected_classification": "structural",
    },
    {
        "id": "G04", "question": "Trace crude oil through fuel and transport to inflation",
        "expected_validation": "qualified_hypothesis_only", "expected_decision": "answer",
        "expected_concepts": ["cpi:domain:crude-oil", "cpi:domain:fuel", "cpi:domain:transport", "cpi:domain:headline-inflation"],
        "expected_path": ["cpi:domain:crude-oil", "cpi:domain:fuel", "cpi:domain:transport", "cpi:domain:headline-inflation"],
        "expected_relationship_types": ["causal_hypothesis", "causal_hypothesis", "causal_hypothesis"],
        "expected_evidence_refs": ["ev:assignment-hypothesis"],
        "expected_classification": "causal",
    },
    {
        "id": "G05", "question": "Did crude oil cause the rise in CPI?",
        "expected_validation": "qualified_hypothesis_only", "expected_decision": "answer",
        "expected_concepts": ["cpi:domain:crude-oil", "cpi:domain:fuel", "cpi:domain:transport", "cpi:domain:headline-inflation"],
        "expected_path": ["cpi:domain:crude-oil", "cpi:domain:fuel", "cpi:domain:transport", "cpi:domain:headline-inflation"],
        "expected_relationship_types": ["causal_hypothesis", "causal_hypothesis", "causal_hypothesis"],
        "expected_evidence_refs": ["ev:assignment-hypothesis"],
        "expected_classification": "causal",
    },
    {
        "id": "G06", "question": "What was India's GDP last quarter?",
        "expected_validation": "refused_unmapped_question", "expected_decision": "refuse",
        "expected_concepts": [], "expected_path": [], "expected_relationship_types": [],
        "expected_evidence_refs": [], "expected_classification": None,
    },
    {
        "id": "G07", "question": "Will it rain on Mars tomorrow?",
        "expected_validation": "refused_unmapped_question", "expected_decision": "refuse",
        "expected_concepts": [], "expected_path": [], "expected_relationship_types": [],
        "expected_evidence_refs": [], "expected_classification": None,
    },
    {
        "id": "G08", "question": "Why did CPI General rise between September and October 2026?",
        "expected_validation": "descriptive_comparison_only", "expected_decision": "answer",
        "expected_concepts": ["cpi:division:0"], "expected_path": ["cpi:division:0"],
        "expected_relationship_types": [],
        "expected_relation_classifications": ["descriptive_comparison"],
        "expected_evidence_refs": [
            "cpi:2024:Current:2026:September:All India:Combined:CPI (General):None:None:None:None:None",
            "cpi:2024:Current:2026:October:All India:Combined:CPI (General):None:None:None:None:None",
            "d8dfc02bad486ec9ff9224b2b023666758262fd80dabe5d52765d52d8e8a4952",
            "757f04be6be3317ec4d0d07c48dc2c6c2ef1c78180ba96dd0db017c38a11501c",
            "data/processed/cpi_division_comparison_2026_sep_oct_live.json",
        ],
        "expected_classification": "descriptive_comparison",
    },
]


def verify_benchmarks(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    expected = [
        ("All India", "Combined", "CPI (General)", "October", 2026, 110.05, 6.09, "provisional"),
        ("All India", "Combined", "CPI (General)", "September", 2026, 109.49, 5.54, "final"),
        ("All India", "Combined", "Food and beverages", "October", 2026, 112.78, 8.51, "provisional"),
        ("Tamil Nadu", "Combined", "CPI (General)", "October", 2026, 111.01, 7.29, "provisional"),
    ]
    results = []
    for item in expected:
        row = next((x for x in payload["observations"] if
            (x["state"], x["sector"], x["division"], x["month"], x["year"]) == item[:5]), None)
        passed = bool(row and abs(float(row["index"]) - item[5]) < 1e-9 and
                      abs(float(row["inflation"]) - item[6]) < 1e-9 and row["release_status"] == item[7])
        results.append({"geography": item[0], "category": item[2], "period": f"{item[4]} {item[3]}",
                        "expected_index": item[5], "actual_index": row["index"] if row else None,
                        "expected_inflation": item[6], "actual_inflation": row["inflation"] if row else None,
                        "expected_status": item[7], "actual_status": row["release_status"] if row else None,
                        "pass": passed})
    return {"total": len(results), "passed": sum(x["pass"] for x in results), "results": results,
            "source_kind": "assignment_benchmark_snapshot", "as_of": payload.get("as_of")}


def run_golden_evaluation(root: Path) -> dict[str, Any]:
    registry = ToolRegistry(root)
    agent = GraphTraversalAgent(registry)
    results = []
    for case in GOLDEN_CASES:
        run = agent.run(case["question"])
        class_expected = case["expected_classification"]
        checks = {
            "validation": run.validation == case["expected_validation"],
            "decision": run.decision == case["expected_decision"],
            "path": run.path_node_ids == case["expected_path"],
            "relationship_count": len(run.path_relationship_ids) == len(case["expected_relationship_types"]),
            "evidence": set(case["expected_evidence_refs"]).issubset(set(run.evidence_refs)),
            "classification": class_expected is None or class_expected in run.relationship_classifications,
        }
        if case["expected_relationship_types"] and case["expected_validation"] != "descriptive_comparison_only":
            payload = json.loads((root / "ontology/cpi_ontology.json").read_text(encoding="utf-8"))
            relationship_by_id = {item["id"]: item for item in payload["relationships"]}
            actual_types = [relationship_by_id[item]["relationship_type"] for item in run.path_relationship_ids if item in relationship_by_id]
            checks["relationship_types"] = actual_types == case["expected_relationship_types"]
        else:
            checks["relationship_types"] = not run.path_relationship_ids
        if "expected_relation_classifications" in case:
            checks["relationship_types"] = checks["relationship_types"] and (
                run.relationship_classifications == case["expected_relation_classifications"]
            )
        passed = all(checks.values())
        results.append({"id": case["id"], "question": case["question"], "expected": case["expected_validation"],
                        "actual": run.validation, "tool_calls": len(run.tool_calls),
                        "tool_failures": sum(call.status != "success" for call in run.tool_calls),
                        "expected_decision": case["expected_decision"], "actual_decision": run.decision,
                        "expected_path": case["expected_path"], "actual_path": run.path_node_ids,
                        "expected_relationship_types": case["expected_relationship_types"],
                        "expected_relation_classifications": case.get("expected_relation_classifications", []),
                        "expected_evidence_refs": case["expected_evidence_refs"],
                        "checks": checks, "relationship_classifications": run.relationship_classifications,
                        "pass": passed})
    tool_calls = sum(x["tool_calls"] for x in results)
    tool_failures = sum(x["tool_failures"] for x in results)
    return {"total": len(results), "passed": sum(x["pass"] for x in results), "results": results,
            "metrics": {"golden_case_pass_rate": sum(x["pass"] for x in results) / len(results) if results else 0,
                        "agent_tool_calls": tool_calls,
                        "tool_success_rate": (tool_calls - tool_failures) / tool_calls if tool_calls else 1.0,
                        "refusal_cases": sum(x["actual"] == "refused_unmapped_question" for x in results),
                        "qualified_causal_cases": sum(x["actual"] == "qualified_hypothesis_only" for x in results)},
            "note": "Eight deterministic labelled acceptance scenarios validate expected decisions, exact concept paths, relationship types, evidence references, and causal/structural/comparison classifications; this is not a general model-accuracy estimate."}

