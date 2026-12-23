# MoSPI CPI NL2SQL Student Questions v3 — Current Evaluation Matrix

**Status:** updated 23 December 2026. This file supersedes the earlier “not evaluated/not supported” matrix. A separate V3 acquisition and bounded query-template engine has since been added. The question results below describe the verified local implementation, not the currently stale public Render deployment.

## Current implementation boundary

The system recognizes all twelve supplied questions through an allowlisted deterministic template engine in `semantic_platform/cpi_queries.py`. It filters separately acquired, source-hashed MoSPI CPI JSON snapshots and an official Item catalogue. It does **not** implement a relational `cpi_data` table, arbitrary SQL generation/execution, or full autonomous SQL-plus-web orchestration. The result is a bounded prompt-specific implementation, not general NL2SQL.

The acquisition is located at `data/acquired/mospi_cpi_benchmark_v3/`: 17 query sets, 149 raw pages and 13,423 deduplicated observations. Page, merged-observation and Item-catalogue SHA-256 checks passed in the local audit.

The V3 acquisition is a runtime dependency of the API and Docker release. The repository `.gitignore` now explicitly includes this acquisition in Git-visible files so the root-context Docker build can package it. The Render dashboard's actual root directory, Dockerfile path and deployed commit still require owner verification.

## Question-level status

| PDF query | Current implementation | Output / coverage | Status |
|---|---|---|---|
| Q1 | Synonym mapping to All India / Rural / CPI General; September 2026. | 6.08% YoY; index 110.11. | Supported |
| Q2 | “Cities” to Urban; veggies/pulses to selected Food sub-classes; August 2026. | Six sub-class rows with index and YoY rates. | Supported |
| Q3 | Reweighted custom exclusion basket: Food groups 01.1–01.3, household energy 04.5 and transport-fuel class 07.2.2 removed. | 4.33497% proxy; 53.04% retained weight. No official MoSPI Core CPI definition. | Partial |
| Q4 | All state/UT Combined CPI General ranking; excludes All India. | Top five: Puducherry 6.86%, Tamil Nadu 6.81%, Odisha 6.71%, Madhya Pradesh 6.68%, Telangana 6.64%. | Supported |
| Q5 | All-state Rural Food August comparison against All India baseline. | Baseline index 110.44; ten State/UTs above it. | Supported |
| Q6 | All India September Urban minus Rural inflation spread across divisions. | 13 division spreads; 26 underlying observations. | Supported |
| Q7 | Tamil Nadu Combined CPI General January–October series. | Ten monthly index values; Jan 105.57 to Oct 111.01. | Supported |
| Q8 | All India Urban July Food leaf items with inflation >10%. | 21 items. Ginger highest at 89.33%. | Supported |
| Q9 | Distinct subclass count from the official 2024 Item metadata catalogue. | 12 expenditure divisions; 162 subclasses total; excludes CPI General aggregate. | Supported (metadata query) |
| Q10 | Kerala May–October household-energy group and available petrol/diesel items plus dated contextual register. | 18 CPI rows; no CNG/LPG CPI item returned; no direct welfare impact measure. | Partial |
| Q11 | Tamil Nadu/Karnataka Combined vegetable/spice sub-classes for July–September plus dated weather/drought context. | 42 CPI rows; no matched mandi price/arrival panel; no causal identification. | Partial |
| Q12 | Exact string codes 01/02, quarterly means of monthly YoY values and imputation audit. | Q1: 3.06/3.53%; Q2: 4.54/4.81%; Q3: 6.09/4.75%. Y audit uses exact division codes plus dot-delimited descendants: 0 `Y`; full acquired hierarchy 1,476 `N`, 774 null, 0 `Y`. Exact division roll-up imputation fields are null. | Supported with quarterly-mean note |

## Classification totals

- **Supported:** 9 questions (Q1, Q2, Q4–Q9, Q12).
- **Partially supported:** 3 questions (Q3, Q10, Q11).
- **Unsupported exact prompts:** 0.

Do not report this as 12/12 general SQL/NL2SQL accuracy. “Supported” means a bounded template produced a source-backed result with coverage checks. Q3 is a custom basket, Q10/Q11 still lack complete hybrid external impact/supply evidence, and Q9 is a metadata catalogue count rather than an observation-table SQL result.

## Separate evaluation suites

| Suite | Result | What it measures |
|---|---:|---|
| V3 PDF benchmark | 9 supported / 3 partial / 0 unsupported | Twelve bounded prompt-specific CPI templates. |
| Golden semantic cases | 8/8 | Eight authored graph-agent paths, comparisons and refusals. |
| Assignment fixtures | 4/4 | Four exact saved CPI tuples with index, inflation and release status. |
| Source manifest | 69 entries pass | Canonical local file inventory and provenance validation. |

These results have different denominators and must not be combined into one score.

## Deployment verification boundary

The local FastAPI OpenAPI schema contains `/api/cpi/benchmark/evaluation`, and the local route returns JSON with 12 questions (9 supported, 3 partial). The public Render OpenAPI schema currently omits that route. Public requests to `/api/cpi/benchmark/evaluation` and `/api/agent/run` return the old SPA HTML (`200 text/html`) rather than API JSON, and public frontend asset fingerprints differ from the current local Vite build. This is not an accepted deployment state. The repository-side acquisition visibility and API fallback corrections are local/uncommitted; no push or deployment has occurred. After an owner-authorized Render rebuild, verify the OpenAPI route, JSON response content types, V3 evaluation counts and current frontend asset hashes.

## Methodology and remaining work

1. Build a governed relational `cpi_data` store or approved SQL execution service, then implement parameterized, read-only SQL and query-plan/row limits.
2. Add schema-grounded general NL2SQL generation and AST validation; keep SQL and execution trace visible.
3. Agree a documented core-inflation exclusion method or present multiple definitions side by side.
4. Automate citation-backed retrieval for Kerala policy/energy effects (Q10).
5. Acquire aligned AGMARKNET mandi prices/arrivals and official weather/crop evidence before attributing Q11 movements to supply factors.
6. Expand imputation audits by geography, sector and hierarchy level; preserve null as distinct from `N`.
7. Create independently reviewed expected-output fixtures for all twelve questions.

For detailed question prompts, template filters, source counts, exact results, evidence limits and future integrations, see [PROJECT_EVALUATION_AND_BENCHMARK_REPORT.md](PROJECT_EVALUATION_AND_BENCHMARK_REPORT.md). For implementation architecture and source modules, see [PROJECT_TECHNICAL_DOCUMENTATION.md](PROJECT_TECHNICAL_DOCUMENTATION.md).
