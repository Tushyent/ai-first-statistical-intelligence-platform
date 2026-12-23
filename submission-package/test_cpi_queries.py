from pathlib import Path

import pytest

from semantic_platform.cpi_queries import CpiBenchmarkQueryEngine
from semantic_platform.cpi_queries import _count_imputation_y_by_division_family


ROOT = Path(__file__).resolve().parents[1]
ENGINE = CpiBenchmarkQueryEngine(ROOT)

QUESTIONS = {
    "Q1": "What was headline retail inflation across villages nationwide in September 2026?",
    "Q2": "Show the year-over-year price surge for kitchen staples like veggies and pulses in cities during August 2026.",
    "Q3": "Calculate the core inflation rate (excluding food and fuel) at the national level for September 2026.",
    "Q4": "Which top 5 States or Union Territories recorded the highest Combined CPI (General) inflation rate in September 2026?",
    "Q5": "List all States where the Rural CPI Index for 'Food and beverages' exceeded the 'All India' Rural index in August 2026.",
    "Q6": "For each Division under the 2024 Base Year, what is the difference between Urban and Rural inflation rates at the All-India level for September 2026?",
    "Q7": "Show the monthly Combined CPI (General) index values for Tamil Nadu from January through October 2026.",
    "Q8": "Which specific Items under the 'Food and beverages' Division had an inflation rate above 10% in the Urban sector during July 2026?",
    "Q9": "How many distinct Sub Classes belong to each of the 12 Divisions in the Current Series (Base Year 2024)?",
    "Q10": "How has fuel inflation and its socioeconomic impact in Kerala been trending over the last 6 months (May to October 2026)?",
    "Q11": "How did vegetable and spice inflation trend in Tamil Nadu and Karnataka during Q3 2026 (July–September), and what regional weather or mandi supply factors drove those movements?",
    "Q12": "What was the Combined inflation rate for Division Code '01' ('Food and beverages') versus Division Code '02' ('Paan, tobacco and intoxicants') across the first three quarters (Q1–Q3) of 2026, and were any values flagged as imputed?",
}


@pytest.mark.parametrize("question_id", QUESTIONS)
def test_pdf_question_routes_to_its_bounded_query(question_id):
    result = ENGINE.answer(QUESTIONS[question_id])
    assert result is not None
    assert result["benchmark_result"]["question_id"] == question_id
    assert result["tool_calls"][0]["name"] == "query_cpi_benchmark"
    assert result["state_history"][-1] == "ANSWERED"


def test_q1_official_september_rural_headline_value():
    result = ENGINE.answer(QUESTIONS["Q1"])["benchmark_result"]
    assert result["rows"] == [["September 2026", "All India", "Rural", "110.11", "6.08"]]


def test_q2_resolves_city_synonym_and_2024_subclass_taxonomy():
    result = ENGINE.answer(QUESTIONS["Q2"])["benchmark_result"]
    assert result["record_count"] >= 5
    assert any("pulses" in row[0].casefold() for row in result["rows"])
    assert any("vegetable" in row[0].casefold() for row in result["rows"])


def test_q3_reweighted_core_estimate_excludes_food_and_fuel_components():
    result = ENGINE.answer(QUESTIONS["Q3"])["benchmark_result"]
    method = result["methodology"]
    assert method["included_weight"] == pytest.approx(53.04, abs=0.02)
    assert method["index_sep_2025"] == pytest.approx(104.1274753, abs=0.0001)
    assert method["index_sep_2026"] == pytest.approx(108.6413700, abs=0.0001)
    assert method["inflation_pct"] == pytest.approx(4.3349699, abs=0.0001)
    assert set(method["excluded_components"]) == {
        "Food and beverages (01.1–01.3)",
        "Electricity, gas and other fuels (04.5)",
        "Fuels and lubricants for personal transport equipment (07.2.2)",
    }
    assert "MoSPI does not publish" in method["warning"]
    assert "Partially supported" in ENGINE.answer(QUESTIONS["Q3"])["benchmark_result"]["status"]


def test_q4_excludes_national_aggregate_from_top_five():
    result = ENGINE.answer(QUESTIONS["Q4"])["benchmark_result"]
    assert len(result["rows"]) == 5
    assert all(row[1] != "All India" for row in result["rows"])
    assert result["rows"][0][1] == "Puducherry"


def test_q5_compares_state_rural_food_index_to_national_row():
    result = ENGINE.answer(QUESTIONS["Q5"])["benchmark_result"]
    assert len(result["rows"]) == 10
    assert all(float(row[1]) > float(row[2]) for row in result["rows"])


def test_q6_returns_thirteen_paired_sector_division_spreads():
    result = ENGINE.answer(QUESTIONS["Q6"])["benchmark_result"]
    assert len(result["rows"]) == 13
    assert result["rows"][0][0] == "CPI (General)"


def test_q7_returns_complete_tamil_nadu_monthly_series():
    result = ENGINE.answer(QUESTIONS["Q7"])["benchmark_result"]
    assert len(result["rows"]) == 10
    assert result["rows"][0][0] == "January"
    assert result["rows"][-1][0] == "October"


def test_q8_returns_only_leaf_items_over_ten_percent():
    result = ENGINE.answer(QUESTIONS["Q8"])["benchmark_result"]
    assert len(result["rows"]) == 21
    assert all(float(row[2]) > 10 for row in result["rows"])
    assert result["rows"][0][0] == "Ginger"


def test_q9_counts_subclasses_in_twelve_expenditure_divisions():
    result = ENGINE.answer(QUESTIONS["Q9"])["benchmark_result"]
    assert len(result["rows"]) == 12
    assert sum(row[2] for row in result["rows"]) == 162
    assert result["source_evidence"][0]["query_name"] == "official_item_catalogue"


def test_q10_separates_household_energy_and_transport_fuel_series():
    response = ENGINE.answer(QUESTIONS["Q10"])
    result = response["benchmark_result"]
    assert len(result["rows"]) == 18
    assert len(result["external_research"]["sources"]) >= 4
    assert "CNG" in response["answer"]


def test_q11_returns_state_subclass_observations_and_caveats_mandi_gap():
    response = ENGINE.answer(QUESTIONS["Q11"])
    result = response["benchmark_result"]
    assert len(result["rows"]) == 42
    assert {row[0] for row in result["rows"]} == {"Tamil Nadu", "Karnataka"}
    assert "AGMARKNET" in response["answer"]


def test_q12_returns_quarter_means_and_imputation_audit():
    response = ENGINE.answer(QUESTIONS["Q12"])
    result = response["benchmark_result"]
    assert len(result["rows"]) == 6
    assert len(result["monthly_detail"]) == 18
    assert result["imputation_audit"]["imputed_y_rows"] == 0
    assert result["imputation_audit"]["observed_n_rows"] == 1476
    assert result["imputation_audit"]["null_rollup_or_nonitem_rows"] == 774
    assert result["imputation_audit"]["quarterly_counts"] == {
        "Q1": {"01": 0, "02": 0},
        "Q2": {"01": 0, "02": 0},
        "Q3": {"01": 0, "02": 0},
    }
    assert "dot-delimited descendants" in response["answer"]
    assert "January–September 2026" in response["answer"]
    assert "Null flags are not treated as N" in response["answer"]


def test_q12_code_matching_uses_exact_code_or_dotted_descendant_only():
    candidate_rows = [
        {"code": "01", "month": "January", "imputation": "Y"},
        {"code": "01.1", "month": "January", "imputation": "Y"},
        {"code": "01.1", "month": "February", "imputation": "Y"},
        {"code": "010", "month": "January", "imputation": "Y"},
        {"code": "010.1", "month": "January", "imputation": "Y"},
        {"code": "02", "month": "January", "imputation": "N"},
        {"code": "02.1", "month": "January", "imputation": "N"},
    ]
    counts = _count_imputation_y_by_division_family(
        candidate_rows, {"01": ("January",), "02": ("January",)},
    )
    assert counts == {"01": 2, "02": 0}


def test_pdf_benchmark_evaluation_marks_custom_core_proxy_as_partial():
    result = ENGINE.evaluate()
    assert result["question_count"] == 12
    assert result["supported_count"] == 9
    assert result["partial_count"] == 3
    assert result["unsupported_count"] == 0


def test_unknown_question_does_not_claim_benchmark_coverage():
    assert ENGINE.answer("What is tomorrow's gold price in Chennai?") is None


def test_agent_api_route_uses_benchmark_engine_before_graph_fallback():
    from semantic_platform.api import AgentQuestion, run_agent

    result = run_agent(AgentQuestion(question=QUESTIONS["Q1"]))
    assert result["benchmark_result"]["question_id"] == "Q1"
