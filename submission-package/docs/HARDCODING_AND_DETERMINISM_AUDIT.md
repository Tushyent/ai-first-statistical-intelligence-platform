# Hardcoding, determinism and generalisation audit

## Executive statement

**Yes, the implementation contains hardcoded behaviour.** Much of it is deliberate domain configuration, fixed acceptance data or deterministic policy. It is not appropriate to describe this prototype as fully dynamic NL2SQL or as a general-purpose autonomous research-agent platform. The key safety property is that deterministic routes and candidate concepts are checked against allowlisted metadata, typed tools, the canonical ontology and evidence before a supported answer is returned.

## Inventory

| Behaviour / location | Classification | Purpose | Impact / limitation |
|---|---|---|---|
| `semantic_platform/agents.py` deterministic intent patterns (`DeterministicModelRouter`) | Intentional deterministic logic | Resolve a bounded CPI question vocabulary to supported intents and canonical concept IDs. | Narrow coverage; synonyms outside the patterns can be clarified/refused. Not open-domain NL2SQL. |
| `semantic_platform/agents.py` period-comparison branch and `semantic_platform/tools.py` `compare_cpi_periods` | Domain-specific fixed workflow | Compare saved All India / Combined September vs October 2026 division observations with page/hash validation. | Does not accept arbitrary states, periods, sectors or SQL expressions. UI examples must say exactly what it compares. |
| `ontology/cpi_ontology.json` and `data/metadata/cpi_filter_metadata.json` | Pinned domain data/configuration | Preserve a reproducible CPI 2024=100 metadata/semantic baseline. | Data is dated and does not refresh at app startup. It is not a dynamically current time series. |
| Four `manual_domain` concepts and three `causal_hypothesis` edges | Explicit manual demonstration/domain assumptions | Represent crude oil → fuel → transport → headline inflation as a hypothesis for guarded qualification. | Not MoSPI-derived facts, measured price series, verified causal edges or causal-effect estimates. They must remain visibly labelled unverified. |
| `semantic_platform/evaluation.py`, `data/fixtures/assignment_benchmark.json` | Fixed acceptance fixtures | Repeatable 8-case golden set and four assignment reference tuples. | Small hand-labelled samples; not statistically representative of general accuracy and not the PDF's 12-query set. |
| `web-ui/src/App.jsx` `samples`, example questions and workflow descriptions | Demo/UI content | Give visitors known supported, qualified and refused questions to try. | Not model-generated discovery. Keep examples aligned with actual routing and outputs; a former TN/All India October label was corrected to the actual All India Sep–Oct comparison. |
| `semantic_platform/cpi_queries.py` `PDF_BENCHMARK_QUESTIONS`, `_identify` and `_q1`–`_q12` | Explicit bounded benchmark templates | Recognize the faculty's twelve known MoSPI V3 questions and apply predefined filters/calculations over the separately acquired, hash-verified JSON snapshot. | Not arbitrary NL2SQL or a relational SQL execution engine. Wording outside the supported recognizers may not map; each question handler has fixed scope and coverage checks. |
| `data/acquired/mospi_cpi_benchmark_v3/manifest.json` and query page snapshots | Dated source acquisition | Preserve the 17 targeted query sets, 149 raw pages, request filters, pagination and content hashes; merge 13,423 unique observations while retaining source lineage. | A dated acquisition, not a continuously refreshed database. A valid digest proves file integrity against the manifest, not external interpretation. |
| `data/acquired/mospi_cpi_benchmark_v3/external_research_context.json` Q10/Q11 | Curated, dated external context | Attach selected official/credible context sources to Kerala energy/fuel and TN/Karnataka rainfall/supply questions. | Not a live web-search agent or a complete hybrid SQL+web pipeline. It does not contain matched AGMARKNET price/arrival observations or prove socioeconomic/causal effects. |
| `semantic_platform/generic_dataset/pipeline.py` role inference, value-node cap and co-occurrence rules | Explicit heuristic rules | Infer candidate column roles and bounded value nodes; mark co-occurrence edges inferred. | Heuristics do not establish domain semantics, business rules or causality. High-cardinality values may be omitted from the graph. |
| Upload guards in `semantic_platform/api.py` and limits in generic dataset pipeline | Operational policy constants | Bound unauthenticated demo uploads (8 MiB, five uploads/caller/minute, row/column limits). | Fixed limits are not learned values; per-process rate limiting is best-effort rather than distributed identity/quota. |
| Proposal publication default and `render.yaml` | Security configuration | Keep public ontology publication disabled unless explicitly enabled. | Reviewer string is not authenticated identity; not a production approval system. |
| Optional Gemini model default/provider selection in `agents.py` and `.env.example` | Configurable optional integration | Let a configured model suggest allowlisted intent/concept candidates. | Not required for evaluated deterministic path; not quality-benchmarked in this submission. Do not imply Gemini drove the reported 8/8. |
| Static UI navigation/pages, fixed workflow stages, table labels and explanatory copy | Product design/content | Present a comprehensible, focused CPI semantic demo. | Finite feature set, not automatically extensible UI. |
| `Dockerfile`, `.gitignore` and `render.yaml` | Explicit deployment contract | Build one React/FastAPI container from the repository root and include the immutable V3 runtime acquisition. | Git-based Docker builds require the repository-root context; V3 acquisition files must remain Git-visible. Render dashboard root/context/deployed revision cannot be inferred from `render.yaml` alone. |
| `semantic_platform/api.py` final SPA fallback | Explicit HTTP routing policy | Serve real static assets and client-side routes while keeping unknown API and JSON-accepting requests as JSON 404 responses. | A route missing from an old deployed backend previously fell through as HTML. Regression tests now protect the local fallback contract; deployed behaviour still requires a fresh Render verification. |

## Synthetic/fallback behavior check

- The four benchmark fixtures are labelled assignment references; the code compares saved live-snapshot values to them. They are not silently substituted as live observations.
- The normalized live observation schema retains unknown release status when the live source did not provide it. Separate fixture status (`final`/`provisional`) must not be copied into live rows.
- Structural ontology concepts are metadata-derived from the pinned MoSPI catalogue. Four manually authored domain concepts and their three hypothesis relationships are separately labelled.
- Uploaded field/value concepts are review-required candidates with evidence identifying the uploaded file. Co-occurrence is labelled inferred and is never upgraded to a causal edge.
- Unsupported questions are clarified or refused; no gold-price feed, GDP dataset, lottery prediction, broad news feed or arbitrary query engine is silently invented.
- The V3 acquisition is a separate immutable snapshot; it does not refresh or replace the canonical CPI comparison snapshot, canonical source manifest or ontology.
- The V3 acquisition is also a required release build input. It must be included in Git-based build contexts; the `.gitignore` exception now exposes its 153 files (149 page files plus manifest/catalogue/observations/context files) without changing their contents.
- Q10/Q11 include a small dated contextual research register; those sources do not substitute for aligned household-impact or mandi price/arrival evidence.

## Generalisation boundaries

1. **Natural-language routing:** deterministic keyword/phrase rules target a small CPI intent set. Optional Gemini is a candidate selector only; typed validation, allowlisted IDs and evidence policies remain authoritative.
2. **SQL/NL2SQL:** twelve explicit V3 query templates are implemented over acquired JSON snapshots. There is no arbitrary SQL generator, SQL parser/executor, relational `cpi_data` database or general query planner. The 9 supported / 3 partial template classifications are not a general NL2SQL accuracy score.
3. **Hybrid research:** Q10/Q11 attach curated external source context, but there is no live research agent, market-price/arrival panel or automated synthesis workflow. Q10 does not measure household/commercial welfare impacts; Q11 cannot prove weather/mandi causation.
4. **Time/geography coverage:** the original normalized comparison remains narrow (selected All India/Tamil Nadu observations for September/October). The separate V3 package broadens coverage question-by-question: selected state/sector/month filters across 17 query sets, 149 pages and 13,423 unique rows. It is still not a complete all-geography, all-sector, all-month database.
5. **Causality:** graph structure, statistical co-occurrence, hypothesis paths and the Q10/Q11 context do not identify effects. No causal identification design or aligned crude-oil/fuel causal panel is included.
6. **Generic data:** column-role and relationship discovery is heuristic; it needs human review and does not provide universal natural-language querying over each upload.
7. **Agents:** the seven named roles are synchronous Python classes coordinated by one `GraphTraversalAgent`, not seven independent LLM services or concurrent agents. The V3 query engine is a separate bounded deterministic template executor. Seven skill files are declarative procedure documents, not a dynamically loaded runtime skill engine.

## Responsible wording for a presentation

Say: “The platform uses deterministic, evidence-checked CPI workflows with optional constrained model-assisted intent interpretation. It demonstrates semantic mapping, graph validation, source provenance, qualified hypotheses and isolated generic dataset candidates.”

Do not say: “The platform answers any NL2SQL question, automatically discovers every domain relationship, proves the cause of inflation, or runs seven autonomous agents.”

## Relevant source locations

- Router/role orchestration: `semantic_platform/agents.py`.
- Tool contracts and fixed comparison: `semantic_platform/tools.py`.
- Concept/relationship/evidence models: `semantic_platform/models.py`.
- Metadata ontology generation and approval: `semantic_platform/ontology.py`.
- Graph/traversal: `semantic_platform/graph.py`.
- Generic upload heuristics: `semantic_platform/generic_dataset/pipeline.py`.
- API/upload/publication guards: `semantic_platform/api.py`.
- Pinned taxonomy and manual concepts: `data/metadata/cpi_filter_metadata.json`, `ontology/cpi_ontology.json`.
- Golden tests and fixtures: `semantic_platform/evaluation.py`, `data/fixtures/`.
- V3 bounded query engine and question tests: `semantic_platform/cpi_queries.py`, `tests/test_cpi_queries.py`.
- V3 acquired source pages/context: `data/acquired/mospi_cpi_benchmark_v3/`.
- Deployment/build contract: `Dockerfile`, `.dockerignore`, `render.yaml`, `web-ui/package-lock.json` and root `.gitignore`.
