# AI-First Statistical Intelligence Platform
## Project summary, faculty benchmarks and execution evidence

**Scope:** local React/FastAPI implementation and the supplied `MoSPI_CPI_NL2SQL_Student_Questions-v3.pdf`
**Data reference:** CPI 2024=100; acquired observations through October 2026
**Status:** dated local evaluation report, 23 December 2026; not a deployment statement

---

## 1. Project introduction

The AI-First Statistical Intelligence Platform is an explainable statistical-data application built around MoSPI's Consumer Price Index. It combines a React interface, FastAPI backend, pinned source data, a metadata-derived ontology, an evidence-labelled NetworkX knowledge graph, a deterministic semantic-agent workflow and a separate bounded CPI benchmark-query engine.

The goal is not merely to display CPI numbers. The platform makes the meaning of dimensions and categories explicit, checks that graph relationships are valid, preserves data provenance, and constrains each answer to the evidence actually available. It can answer structural questions about the CPI taxonomy, show a descriptive comparison, return a qualified domain hypothesis, execute a recognized benchmark template, ask for clarification or refuse unsupported requests.

### Design choices

| Design choice | Reason |
|---|---|
| React + Vite frontend | Fast, accessible single-page application with explicit navigation and workflow state. |
| FastAPI + Pydantic backend | Typed HTTP contracts, schema validation, OpenAPI and one-process deployment. |
| Deterministic-first routing | Repeatable interpretation and less risk of unsupported concept mapping. Optional Gemini can suggest allowlisted IDs but cannot override validation. |
| Canonical ontology | Stable concept identity and explicit hierarchy/relationships, separate from raw observations. |
| NetworkX directed multigraph | Traversal retains edge direction, stable relationship IDs and multiple relationship types between concepts. |
| Evidence on nodes/edges | A found path is revalidated against the canonical ontology and evidence catalogue before it is trusted. |
| Typed tool registry | Each tool has a Pydantic input/output contract, status and duration trace. |
| Bounded query templates for V3 | Known benchmark prompts are easier to test safely than unrestricted generated SQL. This is not general NL2SQL. |
| Isolated generic upload | Temporary CSV/JSON candidate graphs do not mutate the canonical CPI ontology. |
| Docker + Render target | One service is intended to serve the built React SPA and `/api/*` routes from FastAPI. |

Detailed component-level architecture and implementation are in [PROJECT_TECHNICAL_DOCUMENTATION.md](PROJECT_TECHNICAL_DOCUMENTATION.md).

## 2. What is implemented

- React user interface: Overview, How it works, CPI data, Concepts & links, Knowledge graph, Ask a question, Other datasets, Architecture report and Checks & limits.
- FastAPI endpoints for source data, metadata, ontology, graph, observations, comparison, agent runs, evaluation, tools, upload and ontology proposal governance.
- Canonical CPI semantic model: **727 concepts and 725 relationships**, represented as a NetworkX `MultiDiGraph`.
- **15 typed tools** and seven logical agent roles in one Python process (not seven independently hosted LLM services).
- Eight deterministic golden semantic cases.
- Four selected assignment benchmark tuple comparisons.
- Separate V3 CPI query layer with twelve bounded question templates and source-hashed acquisitions.
- Temporary, isolated CSV/JSON ingestion pipeline.

## 3. Four assignment benchmark values

The assignment reference check compares four saved observations with expected index, YoY inflation and release status. The local verifier passes **4/4**.

| Geography | Measure | Period | Expected index | Expected YoY inflation | Release status | Result |
|---|---|---|---:|---:|---|---|
| All India | CPI (General), Combined | October 2026 | 110.05 | 6.09% | Provisional | Pass |
| All India | CPI (General), Combined | September 2026 | 109.49 | 5.54% | Final | Pass |
| All India | Food and beverages, Combined | October 2026 | 112.78 | 8.51% | Provisional | Pass |
| Tamil Nadu | CPI (General), Combined | October 2026 | 111.01 | 7.29% | Provisional | Pass |

**Interpretation:** the four tuples match the dated assignment fixture. October 2026 values are explicitly provisional; do not describe them as final. The comparison is not a full statistical accuracy score and is separate from both the golden suite and the twelve V3 prompts.

## 4. Eight golden semantic examples — actual tool execution

The golden suite is defined in `semantic_platform/evaluation.py`. It tests expected decisions, exact concept paths, edge classifications and evidence references. The current deterministic run passes **8/8**. Each run begins by discovering source metadata, inspecting the schema and building/comparing a non-published ontology candidate. The later calls depend on intent.

### G01 — CPI General hierarchy

**Question:** “Show the CPI General metadata hierarchy.”

**Execution:** `fetch_cpi_metadata` retrieves the pinned dimensions and counts; `inspect_dataset_schema` returns the available CPI dimensions; `generate_ontology_candidate` verifies the candidate is valid and in sync; `validate_ontology` checks concepts, relationships and evidence; `build_knowledge_graph` builds the graph; `find_graph_paths` traverses from the CPI 2024 dataset node to `cpi:division:0`; `get_node_evidence` inspects the dataset and CPI General nodes.

**Result:** `validated_structural_path`, decision `answer`, eight tool calls, evidence `ev:mospi-cpi-filter-metadata`. Confidence is high for the taxonomy path because the answer is a direct, pinned metadata relationship—not a claim about current prices.

### G02 — Food and beverages hierarchy

**Question:** “Show the Food and beverages hierarchy.”

**Execution:** metadata discovery → schema inspection → ontology candidate check → ontology validation → graph build → bounded path search from dataset to `cpi:division:1` → evidence inspection for both endpoints.

**Result:** `validated_structural_path`, decision `answer`, eight calls, evidence `ev:mospi-cpi-filter-metadata`. High confidence for the classification path. It does not imply an observation value for any month or sector.

### G03 — Tamil Nadu geography metadata

**Question:** “Show the Tamil Nadu CPI geography metadata.”

**Execution:** metadata discovery → schema inspection → candidate check → ontology validation → graph build → `find_graph_paths` from CPI dataset to `cpi:state:31` → `get_node_evidence` for dataset and state.

**Result:** `validated_structural_path`, decision `answer`, eight calls, evidence `ev:mospi-cpi-filter-metadata`. High confidence for the existence and identity of the state concept; not a time-series result.

### G04 — Crude oil, fuel, transport and inflation path

**Question:** “Trace crude oil through fuel and transport to inflation.”

**Execution:** metadata discovery → schema inspection → ontology candidate check → `validate_ontology` → `build_knowledge_graph` → `find_graph_paths` with `include_hypotheses=true` → four `get_node_evidence` calls for crude oil, fuel, transport and headline inflation.

**Result:** `qualified_hypothesis_only`, decision `answer`, ten tool calls, evidence `ev:assignment-hypothesis`. Confidence is intentionally limited: it demonstrates the stored proposed conceptual pathway, not measured crude-oil transmission, an estimated effect or proven causality.

### G05 — Causal claim about crude oil

**Question:** “Did crude oil cause the rise in CPI?”

**Execution:** same safe causal workflow as G04: discovery, schema, candidate check, ontology validation, graph build, hypothesis-enabled path search and node-evidence inspection across the four nodes.

**Result:** `qualified_hypothesis_only`, decision `answer`, ten tool calls, evidence `ev:assignment-hypothesis`. The answer is qualified; no empirical causal effect is claimed. A validated causal study would require aligned oil/fuel/CPI series, temporal alignment and an identification strategy.

### G06 — GDP question outside the CPI knowledge base

**Question:** “What was India's GDP last quarter?”

**Execution:** `fetch_cpi_metadata` → `inspect_dataset_schema` → `generate_ontology_candidate`. The router returns unknown intent; no graph validation, path traversal or evidence lookup is performed.

**Result:** `refused_unmapped_question`, decision `refuse`, three calls, no evidence references. High confidence in the refusal boundary; the platform does not have a GDP knowledge base in this workflow.

### G07 — Mars weather question outside scope

**Question:** “Will it rain on Mars tomorrow?”

**Execution:** metadata discovery → schema inspection → ontology candidate check → unknown intent → refusal. No graph traversal is attempted.

**Result:** `refused_unmapped_question`, decision `refuse`, three calls, no evidence references. The workflow avoids inventing a weather forecast from CPI data.

### G08 — CPI General September–October movement

**Question:** “Why did CPI General rise between September and October 2026?”

**Execution:** `fetch_cpi_metadata` → `inspect_dataset_schema` → `generate_ontology_candidate` → `compare_cpi_periods`. The comparison tool checks the two saved All India/Combined periods, all 13 division rows, headline observation identifiers and raw-record SHA-256 provenance.

**Result:** `descriptive_comparison_only`, decision `answer`, four calls. It reports the CPI General index change from 109.49 to 110.05 (+0.56 points) and the inflation-rate movement from 5.54% to 6.09% (+0.55 percentage points), with division co-movements. It explicitly does not call those movements weighted contributions or causes.

### Golden-suite interpretation

The eight examples pass their authored expected checks. The suite is valuable regression evidence for defined paths, not an empirical measure of accuracy over unseen prompts. The suite's denominator is eight; it is not the faculty PDF's twelve-query denominator.

## 5. Faculty MoSPI CPI NL2SQL Student Questions v3

The faculty PDF states that Q1–Q9 and Q12 evaluate SQL/semantic translation over a relational `cpi_data` schema, while Q10–Q11 add external web research to explain regional socioeconomic/supply-side impacts. The implementation in this project is a **bounded deterministic template query layer**, not a relational SQL engine. `CpiBenchmarkQueryEngine` recognizes the known prompt family, dispatches one allowlisted handler and returns a `query_cpi_benchmark` tool-call record with a result, coverage checks and source-page evidence.

All twelve prompts can now be recognized by the local engine. The latest classification is **9 supported, 3 partially supported, 0 unsupported**. “Supported” means the bounded implementation returned the expected acquired-data result for that template. It does not mean arbitrary SQL is generated, the faculty has independently graded the result, or broad NL2SQL accuracy is established.

### Q1 — Domain synonyms: headline Rural inflation

**Faculty prompt:** “What was headline retail inflation across villages nationwide in September 2026?”

**Handler and mapping:** Q1 template; “villages” maps to Rural, “nationwide” to All India and “headline retail inflation” to CPI (General). One `query_cpi_benchmark` tool call applies 2026/September/All India/Rural/General filters.

**Result:** 6.08% YoY; index 110.11; one observation from the Q01 acquisition (one raw source page in the acquisition manifest; result references two source evidence records including the acquisition/manifest context). **Classification: supported.**

**Reliability and limits:** high for this exact filter/period because a direct source observation is present and validated. Does not demonstrate open-ended synonym translation beyond the recognized prompt family.

### Q2 — Colloquial category terms: vegetables and pulses

**Faculty prompt:** “Show the year-over-year price surge for kitchen staples like veggies and pulses in cities during August 2026.”

**Handler and mapping:** Q2 maps “cities” to Urban, “price surge” to YoY inflation and the informal category terms to the relevant 2024-base COICOP sub-classes under Food and beverages. One `query_cpi_benchmark` call filters the acquired All India/Urban/August Food hierarchy.

**Result:** six selected vegetable/pulses sub-class rows; the output includes the index and YoY inflation for each. **Classification: supported.**

**Reliability and limits:** high for the explicit sub-class records returned. The mapping reflects the CPI 2024 taxonomy; it does not imply vegetables and pulses are separate divisions or necessarily top-level groups.

### Q3 — Derived exclusion logic: “core inflation”

**Faculty prompt:** “Calculate the core inflation rate (excluding food and fuel) at the national level for September 2026.”

**Handler and mapping:** Q3 combines all 43 All India/Combined group weights for September 2025 and 2026 with the matched 07.2.2 transport-fuel class records. One `query_cpi_benchmark` call executes the explicit basket calculation and validates the components/weights.

**Result:** 4.33497% YoY (rounded 4.33%); derived index 104.12748 for Sep-2025 and 108.64137 for Sep-2026; retained weight 53.04%. The declared exclusions are Food and beverages groups 01.1–01.3, household energy group 04.5, and transport fuels/lubricants class 07.2.2, with non-fuel residual weight retained within parent group 07.2. **Classification: partially supported.**

**Reliability and limits:** the arithmetic is reproducible under the stated custom exclusion basket and official component weights. It is not a published MoSPI Core CPI measure. The CPI 2024 taxonomy separates household energy and personal-transport fuels; “core” has no single agreed official definition in the [MoSPI Expert Group Report on Comprehensive Updation of CPI (January 2026)](https://www.mospi.gov.in/uploads/documents/documents/1770882257889-Expert_Group_Report_CPI.pdf), whose Chapter 9 recommendations advise against publishing an official core measure at this stage. The output must retain the custom-basket label and caveat. Future work: faculty-approved exclusion crosswalk and parallel sensitivity estimates for alternative baskets.

### Q4 — Top-five State/UT ranking

**Faculty prompt:** “Which top 5 States or Union Territories recorded the highest Combined CPI (General) inflation rate in September 2026?”

**Handler and mapping:** Q4 filters Current/2024-base/September/Combined/CPI General for state codes, explicitly excluding the All India aggregate, then sorts YoY inflation descending. One `query_cpi_benchmark` call.

**Result:** Puducherry 6.86%; Tamil Nadu 6.81%; Odisha 6.71%; Madhya Pradesh 6.68%; Telangana 6.64%. Five result rows, supported by the Q04 state acquisition (36 source records before selecting the top five). **Classification: supported.**

**Reliability and limits:** high for this acquired ranking and filter. It is limited to the acquired source period/series and does not assert that the ranks remain current after later source revisions.

### Q5 — State-versus-national Rural Food comparison

**Faculty prompt:** “List all States where the Rural CPI Index for 'Food and beverages' exceeded the 'All India' Rural index in August 2026.”

**Handler and mapping:** Q5 acquires all state/UT codes plus All India, Rural, August 2026 and Food and beverages. It first obtains the All India comparison baseline, then returns state rows above that value. One `query_cpi_benchmark` call.

**Result:** All India baseline index 110.44. Ten State/UTs exceed it: Kerala 119.75; Punjab 114.43; Maharashtra 112.47; Puducherry 112.02; Dadra and Nagar Haveli and Daman and Diu 111.97; Uttarakhand 111.93; Karnataka 111.42; Tamil Nadu 111.17; Goa 110.67; Himachal Pradesh 110.67. Eleven output rows including the baseline; source query 7,359 rows/74 pages. **Classification: supported.**

**Reliability and limits:** high for the acquired state set and self-comparison logic. The complete state/UT list is constrained to the source metadata codes captured at acquisition time.

### Q6 — Urban minus Rural spread for each division

**Faculty prompt:** “For each Division under the 2024 Base Year, what is the difference between Urban and Rural inflation rates at the All-India level for September 2026?”

**Handler and mapping:** Q6 filters All India/September 2026 and both Urban and Rural sectors across all 13 division records, pairs the two sectors for each division and calculates Urban minus Rural in percentage points. One `query_cpi_benchmark` call.

**Result:** 13 division spreads (26 source observations/2 pages). Examples: CPI General −1.20 pp; Clothing and footwear −1.65 pp; Education services +1.56 pp; Food and beverages −0.95 pp. **Classification: supported.**

**Reliability and limits:** high for the acquired paired records and the stated subtraction. Sign convention is Urban minus Rural; it is a difference in reported YoY inflation rates, not a difference in index levels or causal explanation.

### Q7 — Tamil Nadu monthly Combined headline series

**Faculty prompt:** “Show the monthly Combined CPI (General) index values for Tamil Nadu from January through October 2026.”

**Handler and mapping:** Q7 filters Tamil Nadu/Combined/CPI General and month codes 1–10, then sorts by calendar month. One `query_cpi_benchmark` call.

**Result:** all ten months are present: Jan 105.57; Feb 105.30; Mar 105.29; Apr 105.81; May 107.14; Jun 108.16; Jul 108.77; Aug 109.47; Sep 110.26; Oct 111.01. Corresponding YoY inflation rises from 3.35% in January to 7.29% in October. Ten rows, one acquisition page. **Classification: supported.**

**Reliability and limits:** high for the ten saved monthly observations. October 2026 status must retain the source's provisional release status where the source exposes it; this template reports the saved observation values and does not revise later releases automatically.

### Q8 — Urban leaf items above 10% inflation

**Faculty prompt:** “Which specific Items under the 'Food and beverages' Division had an inflation rate above 10% in the Urban sector during July 2026?”

**Handler and mapping:** Q8 filters All India/Urban/Food and beverages/July 2026 and retains only leaf rows with a non-empty item and inflation strictly above 10%. One `query_cpi_benchmark` call.

**Result:** 21 items meet the threshold (219 source records across three pages before leaf/threshold selection). Highest examples include Ginger 89.33%, Garlic 33.75%, Coconut: copra 26.46%, Pears/nashpati 20.45%, Onion 19.97% and Chicken 19.35%. **Classification: supported.**

**Reliability and limits:** high for the acquired filter and threshold. These are item-level YoY values, not household expenditure contributions or price-level changes.

### Q9 — Distinct sub-class counts by 12 COICOP divisions

**Faculty prompt:** “How many distinct Sub Classes belong to each of the 12 Divisions in the Current Series (Base Year 2024)?”

**Handler and mapping:** Q9 reads the official MoSPI Item-level metadata catalogue and counts distinct child sub-classes by expenditure division. One `query_cpi_benchmark` call; source is the catalogue hash in the acquisition manifest, not observation rows.

**Result:** counts for divisions 1–12 are **50, 7, 11, 12, 18, 11, 18, 8, 13, 4, 3 and 7**, respectively; total 162. It excludes CPI (General), which is the headline aggregate and explains why the item catalogue has 13 top-level entries including General but the requested expenditure taxonomy has 12. **Classification: supported (metadata query).**

**Reliability and limits:** high as a metadata taxonomy count. It is not a SQL `COUNT(DISTINCT sub_class)` over monthly observation records and does not depend on monthly series coverage.

### Q10 — Kerala fuel/energy trend and socioeconomic impact

**Faculty prompt:** “How has fuel inflation and its socioeconomic impact in Kerala been trending over the last 6 months (May to October 2026)?”

**Handler and mapping:** Q10 combines two distinct CPI components: group 04.5 “Electricity, gas and other fuels” (six monthly observations) and available transport-fuel items (petrol/diesel rows; 12 rows total). The `query_cpi_benchmark` call also attaches the dated Q10 external-context register.

**Result:** 18 CPI rows across May–October and four source-page references in the output. The current 2024 taxonomy does not contain one single “Fuel and light” division. CNG and LPG item values are not present in the acquired Kerala records. External context mentions the KSERC retail electricity tariff schedule (issued 5 December 2024, effective through 31 March 2027), energy/transport context and source documents. **Classification: partially supported.**

**Reliability and limits:** the separate observed CPI series are useful; their indices are not added or averaged into a synthetic “fuel” index. The external context is a small dated evidence register, not complete automated web research or a measured household/commercial impact model. Future work: acquire direct KSEB/KSERC tariff notices, Kerala State Planning Board and RBI analysis, transport/LPG updates, household expenditure exposure and aligned time-period evidence. Clearly separate observed facts from plausible impacts.

**External context sources retained in the acquisition:**

| Publisher / date | Source | How it is used / limitation |
|---|---|---|
| Kerala State Electricity Regulatory Commission · 5 Dec 2024 | [Retail electricity tariff schedule](https://dev.erckerala.org/api/storage/orders/DHbrNDrCvxmdGffDdSjHklbBvcbgp7RRxXEdQPSl.pdf) | The published tariff schedule runs through 31 Mar 2027; it does not calculate individual household bills. |
| Indian Oil Corporation · 1 May 2026 | [Retail petrol, diesel and LPG price statement](https://www.iocl.com/NewsDetails/59420) | Public-sector retail petrol/diesel/domestic LPG were reported unchanged; a dated national notice, not a Kerala monthly CPI observation. |
| Reserve Bank of India · Oct 2026 | [RBI Bulletin](https://rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=24516) | National retail-price/crude context through October; not Kerala-specific pass-through or welfare measurement. |
| Manorama News · 3 Oct 2026 | [Nayara Energy fuel price report](https://www.manoramanews.com/business/economy/retail/2026/10/03/nayara-energy-fuel-price-hike-kerala-petrol-diesel-rates.html) | Private-retailer pricing; not the public-sector retail selling-point series used in the cited CPI fuel methodology. |
| MoSPI / NSO · Jan 2026 | [Expert Group CPI report](https://www.mospi.gov.in/uploads/documents/documents/1770882257889-Expert_Group_Report_CPI.pdf) | Methodology context for public-sector fuel-price collection; not a monthly Kerala price observation. |

### Q11 — Tamil Nadu/Karnataka vegetables, spices and supply factors

**Faculty prompt:** “How did vegetable and spice inflation trend in Tamil Nadu and Karnataka during Q3 2026 (July–September), and what regional weather or mandi supply factors drove those movements?”

**Handler and mapping:** Q11 filters the two states, Combined sector, July–September and the selected vegetable/spice sub-classes. It returns seven selected sub-classes per state-month, 42 observations total, plus the dated Q11 external-context register. One `query_cpi_benchmark` call.

**Result:** 42 separate CPI sub-class observations. Context includes TNAU-reported Tamil Nadu southwest monsoon rainfall of 254 mm vs 292 mm normal (13% deficit) as of 22 September and a Government of Karnataka drought context source. An AGMARKNET portal pointer is recorded, but no matched mandi price/arrival panel is acquired. **Classification: partially supported.**

**Reliability and limits:** CPI sub-class observations are source-backed; weather/drought evidence is contextual association only. The current response cannot establish that weather or mandi supply caused the CPI movement. Future work: acquire daily/weekly AGMARKNET commodity prices and arrivals by market, align state/district/commodity/time units with CPI sub-classes, use official rainfall and crop-impact evidence, and undertake a defensible lagged/controlled analysis before describing drivers.

**External context sources retained in the acquisition:**

| Publisher / date | Source | How it is used / limitation |
|---|---|---|
| Tamil Nadu Agricultural University · 22 Sep 2026 | [District-level rainfall forecast / southwest-monsoon summary](https://www.agritech.tnau.ac.in/tnaupressnotes/pdf/2026/District%20Level%20North%20East%20Monsoon%20Rainfall%20Forecast%202026%20-%20English.pdf) | 254 mm vs 292 mm normal (13% deficit) through 22 Sep; state-level rainfall context, not market-level commodity evidence. |
| Government of Karnataka · Aug 2026 | [Kharif 2026 drought-affected taluk proceedings](https://cdn.s3waas.gov.in/s33621f1454cacf995530ea53652ddf8fb/uploads/2026/10/17915300667036.pdf) | 437 mm vs 635 mm normal through 21 Aug (31% deficit); drought context, not a matched arrivals/price series. |
| Karnataka State Disaster Management Authority · 14 Aug 2026 | [Ground-truthing notification for Kharif drought assessment](https://kla.kar.nic.in/council/Replies/unstarred/18082026/usq254%2818082026%29.pdf) | Interim 411 mm vs 579 mm normal through 13 Aug (29% deficit); does not cover all Q3 or identify CPI drivers. |
| Directorate of Marketing and Inspection, Government of India · undated portal | [AGMARKNET](https://agmarknet.gov.in/) | Official market-price/arrival discovery portal; no matched Jul–Sep 2026 TN/KA commodity-market extract is included in this acquisition. |

### Q12 — Division codes 01/02, quarterly means and imputation

**Faculty prompt:** “What was the Combined inflation rate for Division Code '01' ('Food and beverages') versus Division Code '02' ('Paan, tobacco and intoxicants') across the first three quarters (Q1–Q3) of 2026, and were any values flagged as imputed?”

**Handler and mapping:** Q12 uses the exact string division codes `01` and `02`, All India/Combined/Current/2024-base, January–September. It builds Q1/Q2/Q3 from the three monthly division roll-up YoY values and separately audits imputation flags for each exact division code plus dot-delimited descendants (for example `01.1`), excluding sibling prefixes such as `010`. One `query_cpi_benchmark` call covers 2,250 acquired rows across 23 raw pages.

**Result:** quarterly arithmetic means of monthly YoY inflation (not official quarterly CPI indices):

| Quarter | Code 01 Food and beverages | Code 02 Paan, tobacco and intoxicants |
|---|---:|---:|
| Q1 2026 | 3.06% | 3.53% |
| Q2 2026 | 4.54% | 4.81% |
| Q3 2026 | 6.09% | 4.75% |

The six exact division-level monthly roll-up series have null imputation fields. The separate exact-code-plus-descendants Y audit finds zero `Y` flags for the nine quarter/month checks. Across all 2,250 records in the acquired division-01/02 hierarchies, there are 1,476 `N` flags, 774 null flags and zero `Y` flags. **Null is not silently treated as `N`.** **Classification: supported with a quarterly-mean note.**

**Reliability and limits:** code mapping and all nine monthly values per division are acquired. Imputation code matching accepts only an exact division code or its dot-delimited descendants, preventing sibling prefix collisions. The monthly table values remain the exact division roll-ups; the Y audit is separately aggregated over the division code family. Quarter values are means of monthly YoY percentages, not official quarterly index/inflation statistics. The N/null summary is scoped to the acquired Current/Combined/All India hierarchy and Jan–Sep 2026, not every source observation across all dimensions.

## 6. V3 coverage score and interpretation

| Classification | Questions | Count |
|---|---|---:|
| Supported bounded result | Q1, Q2, Q4, Q5, Q6, Q7, Q8, Q9, Q12 | 9 |
| Partial result / explicit methodological or external evidence gap | Q3, Q10, Q11 | 3 |
| Unsupported prompt | None in the exact V3 set | 0 |

This is **not a 12/12 SQL/NL2SQL score**. The system recognizes each supplied prompt through a bounded handler; it does not generate arbitrary SQL against the faculty's hypothetical relational table. Q10/Q11 have contextual source records but are not full automated external-research workflows. “Supported” indicates that the bounded handler completed its documented computation and coverage checks, not independent faculty approval or generalized accuracy on unseen language.

## 7. Acquired data and provenance summary

The separate V3 acquisition package contains **17 targeted query sets, 149 raw pages and 13,423 deduplicated observations**. The 149 pages and merged observation/catalogue files match their recorded SHA-256 values. Query pages preserve original API responses and request metadata; the merged rows retain their query/page lineage. The separate V3 acquisition does not overwrite canonical CPI comparison snapshots, the canonical source manifest or `ontology/cpi_ontology.json`.

The query engine returns source-page evidence references and SHA-256 digests with each question result. The Q9 catalogue query refers to the separately hashed official Item catalogue. A matching hash establishes byte integrity relative to the recorded manifest; it does not prove that an interpretation or external contextual claim is true.

## 8. Future implementation required for a full faculty-specification match

1. **SQL layer:** materialize a documented `cpi_data` relational schema (or approved SQL/API source), load and index the complete observation series, and implement parameterized, read-only SQL with query-plan/result limits.
2. **General NL2SQL:** ground a model-generated SQL AST against schema metadata; validate columns, codes, grouping, date order, joins, null handling and row limits; keep SQL generation and SQL execution trace visible.
3. **Expected-answer fixtures:** obtain faculty-approved expected rows and exact rounding/aggregation rules for Q1–Q12; compare results and release status independently.
4. **Q3 methodology:** approve the exclusion basket and publish sensitivity analyses for alternative definitions. Never call the current custom proxy official CPI core inflation.
5. **Q10 impact synthesis:** automate retrieval from Kerala State Planning Board, KSERC/KSEB, RBI, transport and LPG sources; retain publication/event dates and distinguish tariff context from observed welfare impacts.
6. **Q11 supply synthesis:** acquire matched AGMARKNET mandi arrivals/prices and official rainfall/crop reports; harmonize commodities, markets, districts and periods; test lags/confounders before making causal claims.
7. **Imputation coverage:** extend Q12 beyond two divisions/one geography/one sector and define whether flags are audited at roll-up, group, class, sub-class or item level.
8. **Operational hardening:** add authenticated review roles, durable storage, queueing for larger jobs, shared rate limits, tracing/metrics, repeatable Docker builds and deployed smoke tests.

## 9. Verification and release boundary

Local code and public deployment are separate:

- The public Render service was read-only checked during this audit. `/api/health` and `/api/observations/division-comparison` currently returned HTTP 200, and a tiny CSV upload returned HTTP 200 with two rows. This does not explain an earlier reported upload failure; no matching Render traceback was available.
- The public app's frontend assets and API do **not** include the new V3 query route at the time checked. Public `/openapi.json` does not list `/api/cpi/benchmark/evaluation`; requests to both `/api/cpi/benchmark/evaluation` and `/api/agent/run` return HTTP 200 with `text/html` (the old SPA shell), while older API paths such as `/api/tools` and `/api/evaluation/benchmarks` remain JSON. Public JS/CSS hashes also differ from the local production build. This proves the deployed app is not the current local V3 build, but it does not identify the Render dashboard's exact deployed commit or build-context setting.
- A repository-side build-input defect was identified: `data/acquired/mospi_cpi_benchmark_v3/` contained the required 149-page snapshot locally but was absent from Git's visible tree. The narrow `.gitignore` inclusion now exposes the acquisition so a root-context Git-based Docker build can copy it. This correction is local and uncommitted; the public service has not been redeployed.
- Current public checks returned HTTP 200 for `/`, `/api/health`, `/api/observations/division-comparison`, and `/api/evaluation/benchmarks` (4/4). The V3 path is still HTML rather than JSON. `/api/evaluation` timed out in the latest bounded request. Do not infer that a 200 HTML response means an API request succeeded.
- No commit, push or deployment was performed during this work.
- A real Docker image build was not run because Docker Desktop's Linux engine was unavailable.
- The local frontend Vite build passed after the production fallback regression was added. The complete post-change Python suite passes 183/183; focused API tests pass 27/27, including JSON 404 for unknown `/api` paths, the V3 evaluation JSON route and JSON-Accept fallback behaviour. Fresh same-origin Playwright acceptance passed for Q11 (42 records, seven source pages), two-row CSV candidate ingestion and 390px no-overflow layout, with no page errors or failed requests. A clean production-layout simulation passed all critical endpoints and response-type checks; it is not a real Docker build.

The release report should always preserve those distinctions. A correct local test run does not prove that Render is serving that source revision. Render dashboard access is required to confirm the service root directory, Dockerfile path, build context, deployed commit and latest build logs. The intended settings are repository root `.` as the Docker context and `Dockerfile` at the root; after the owner-authorized rebuild, verify OpenAPI route registration plus JSON content types for `/api/cpi/benchmark/evaluation` and `/api/agent/run`. No deployment was performed by this audit.

## 10. Source files and references

- Faculty requirement: `reports/MoSPI_CPI_NL2SQL_Student_Questions-v3.pdf` and `.txt`.
- Bounded question engine: `semantic_platform/cpi_queries.py`.
- Acquired V3 source data: `data/acquired/mospi_cpi_benchmark_v3/`.
- API routing: `semantic_platform/api.py`.
- Eight golden definitions: `semantic_platform/evaluation.py`.
- Agent orchestration: `semantic_platform/agents.py`.
- Tool contracts: `semantic_platform/tools.py`.
- Ontology and graph: `semantic_platform/ontology.py`, `semantic_platform/graph.py`, `ontology/cpi_ontology.json`.
- Assignment fixture verifier: `scripts/verify_benchmarks.py`.
- Source integrity verifier: `scripts/verify_source_manifest.py`.
- Detailed implementation: `PROJECT_TECHNICAL_DOCUMENTATION.md`.

---

**Final interpretation:** the platform demonstrates a carefully bounded, evidence-preserving CPI semantic workflow and now implements all twelve supplied V3 question templates with explicit partial coverage on Q3/Q10/Q11. It should be presented as an implemented prototype with a strong deterministic semantic layer—not as a complete general-purpose NL2SQL or causal socioeconomic research system.
