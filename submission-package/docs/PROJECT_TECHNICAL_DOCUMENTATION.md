# AI-First Statistical Intelligence Platform
## Detailed project, architecture and implementation documentation

**Project type:** React + FastAPI statistical intelligence prototype
**Reference domain:** MoSPI Consumer Price Index (CPI), base year 2024=100
**Semantic-layer focus:** Track B — concepts, ontology, evidence-backed relationships, graph traversal and controlled question answering
**Additional benchmark work:** bounded execution of the 12-question MoSPI CPI NL2SQL Student Questions v3 set
**Workspace:** `02_FINAL_SUBMISSION_WEB_DEMO`
**Documentation status:** describes the checked local source tree; it is not a statement that this version is deployed publicly.

---

## 1. Executive summary

The AI-First Statistical Intelligence Platform is an explainable statistical-data application. Its goal is to make official statistical data easier to discover, understand, connect to a formal domain model, navigate and query, while preserving the source evidence and the limits of what the data can support.

The project addresses a common gap in data applications: loading a table or producing a chart is not enough to make the meaning of the data explicit. Statistical dimensions, category hierarchies, geographic scopes, period definitions, source versions and relationships all affect whether a question has been interpreted correctly. The platform therefore places a semantic layer between the source data and the answer workflow.

The built-in MoSPI CPI dataset is the reference domain. MoSPI metadata supplies dimensions and hierarchy; saved CPI observations and immutable raw-response pages supply numerical evidence; a canonical ontology represents stable concepts and typed relationships; a NetworkX graph supports bounded traversal; and a deterministic agent coordinator chooses a supported workflow. Answers retain validation labels, evidence references, source-page hashes and methodological limitations.

The application also includes a separate generic CSV/JSON workbench. It profiles an uploaded dataset, proposes a temporary candidate semantic model and graph, and returns a preview without changing the canonical CPI ontology. A later extension adds a separate bounded query-template engine for the twelve questions in the faculty's MoSPI CPI Student Questions v3 PDF. That engine is not a general-purpose SQL engine or unrestricted NL2SQL generator.

## 2. Problem statement and goals

### 2.1 Problem

Statistical data is often distributed across APIs, metadata catalogues, spreadsheets and reports. A natural-language request may use terms such as “villages”, “nationwide”, “kitchen staples” or “headline retail inflation”, while the source API expects exact filter codes and hierarchy levels. Even after records are retrieved, a system must distinguish a division roll-up from a group or item row, avoid mixing Rural and Urban series, preserve the period and release status, and avoid presenting association as causation.

### 2.2 Project goals

1. **Source transparency:** retain source URLs, request parameters, retrieval times, page numbers, row counts, byte sizes and SHA-256 hashes.
2. **Semantic consistency:** convert source metadata into stable concepts with explicit IDs, parent relationships and definitions.
3. **Ontology validation:** reject invalid IDs, unresolved parents, invalid relationship endpoints, missing evidence references and inconsistent relationship classifications.
4. **Graph navigation:** represent concepts as nodes and relationships as directed, keyed edges; support bounded traversal and node/edge inspection.
5. **Evidence-based answers:** return a structural answer, descriptive comparison, qualified hypothesis, clarification or refusal according to what is actually supported.
6. **Safe data extension:** accept small CSV/JSON datasets into a temporary, isolated candidate model without mutating the canonical CPI ontology.
7. **Evaluation:** keep golden semantic acceptance, assignment fixture checks, source-manifest verification and the faculty's twelve-question benchmark as separate score sets.
8. **Demonstrability:** provide one React UI for the source, semantic, graph, agent, upload and evaluation workflows, with readable loading, empty and error states.

### 2.3 Non-goals and boundaries

The current application is a demonstration/research prototype. It is not a general enterprise data lake, unrestricted SQL workbench, general open-domain assistant, causal inference engine, authenticated multi-user workflow platform, or durable cloud database. The deterministic router and bounded query templates intentionally refuse unsupported requests. The application does not calculate official CPI contributions or assert empirical causal drivers without the necessary aligned data and methodology.

## 3. High-level architecture

```text
                           USER / BROWSER
                                  |
                                  v
                      React 19 + Vite 8 SPA
       Overview | Workflow | CPI Data | Ontology | Graph | Agent
                Upload Workbench | Report | Evaluation
                                  |
                             HTTP / JSON
                                  |
                                  v
                    FastAPI + Uvicorn application
                                  |
          +-----------------------+------------------------+
          |                       |                        |
          v                       v                        v
   CPI / provenance API   Semantic agent workflow   Generic CSV/JSON
   saved source files     + typed tool registry     candidate pipeline
          |                       |                        |
          v                       v                        v
   MoSPI snapshots        Ontology validation       Temporary candidate
   raw pages + hashes     NetworkX graph            ontology + graph
   metadata + records     bounded path/evidence     no CPI mutation
          |
          +-----------------------+
                                  |
                                  v
                      CPI bounded query engine
                       (V3 templates Q1–Q12)
                                  |
                                  v
                    AgentRun / query result JSON
                                  |
                                  v
               React answer, tables, evidence and limits

PRODUCTION INTENT:
Browser -> HTTPS -> one Docker container -> FastAPI serves /api/*
                                      and web-ui/dist for the SPA
```

### 3.1 Main technologies and design choices

| Area | Technology | Why it is used |
|---|---|---|
| Frontend | React 19 | Component-based UI with explicit state for navigation, loading, results and filters. |
| Frontend tooling | Vite 8 | Fast development server and production static bundle. |
| Styling | Project CSS | Keeps the demo self-contained, supports responsive layouts, internal table scrolling and print styles. |
| Backend | FastAPI | Typed HTTP endpoints, request validation, OpenAPI docs, JSON responses and static SPA serving. |
| ASGI server | Uvicorn | Runs FastAPI locally and inside the Render Docker service. |
| Domain contracts | Pydantic 2 | Validates concepts, relationships, evidence, agent runs and tool inputs/outputs. |
| Graph model | NetworkX `MultiDiGraph` | Directed edges, stable edge keys and parallel typed relationships. |
| HTTP client | httpx | MoSPI API integration and optional model-provider calls. |
| CPI source | Official MoSPI CPI API and pinned JSON snapshots | Preserves official metadata/observations and enables repeatable validation. |
| Testing | pytest + Playwright | Backend/unit/API regression and browser acceptance. |
| Packaging | Multi-stage Dockerfile | Builds React with Node 22 and runs FastAPI with Python 3.11. |
| Hosting target | Render Docker web service | One same-origin service for frontend and API. |

The runtime defaults to deterministic interpretation. An optional Gemini adapter may propose a route using an allowlist of ontology IDs, but model output is never authoritative for graph validity, evidence or publication. The deterministic tools and validation logic remain the trust boundary.

## 4. Application layers

### 4.1 Presentation layer — React UI

**Main files:** `web-ui/src/main.jsx`, `web-ui/src/App.jsx`, `web-ui/src/styles.css`, `web-ui/vite.config.js`.

The React app is a single-page application. Its navigation exposes:

- **Overview:** platform metrics, source status and the main application story.
- **How it works:** the eight-stage pipeline and the role of each stage.
- **CPI data:** source extraction, raw JSON pages, metadata catalogue, normalized observations and benchmark comparisons.
- **Concepts & links:** ontology search, origin filters, concept selection and relationship inspection.
- **Knowledge graph:** graph visualization, node search, hypothesis-edge toggle, inspector and JSON export.
- **Ask a question:** curated examples, free-text CPI question, workflow execution, progress state, answer, result table and evidence expansion.
- **Other datasets:** CSV/JSON upload, profile, candidate model and graph preview.
- **Architecture report:** layer, role, tool, state and implementation explanations.
- **Checks & limits:** four assignment fixture checks, eight golden cases and twelve V3 question evaluations.

The frontend reads the API base from `VITE_API_BASE_URL`; in the intended same-origin production topology it is empty and the React app calls relative `/api/...` routes. Locally, Vite proxies `/api` to FastAPI on port 8001. An explicitly configured API base bypasses the proxy and must be allowed by backend CORS settings.

UI design choices include explicit resource-specific loading/error indicators, workflow feedback that reflects real request execution (not invented streamed tool events), keyboard support for graph nodes, internal scrolling for wide tables, readable metadata and small-screen text wrapping. The current stylesheet includes a hash/reference wrapping rule to prevent long identifiers from widening the page on mobile.

### 4.2 API and orchestration layer

**Main file:** `semantic_platform/api.py`.

FastAPI constructs the service, registry, graph agent, bounded CPI query engine and generic dataset pipeline. It exposes endpoints for health, overview, metadata, ontology, graph, observations, source manifest, division comparison, agent execution, V3 query evaluation, golden evaluation, assignment benchmarks, tool schemas, upload, proposal preview and proposal publication.

Important boundaries:

- Request payloads use Pydantic models and explicit limits.
- Uploads are accepted as multipart data and passed to the generic pipeline in temporary mode.
- Unexpected upload failures are logged with a correlation ID; the response includes the matching `X-Request-ID` without exposing internal tracebacks to the caller.
- The React static fallback is mounted only if `web-ui/dist/index.html` exists. Unknown `/api/...` paths and requests explicitly accepting JSON return JSON 404 rather than accidentally returning the SPA HTML. Tests cover the registered V3 evaluation route and both fallback guards.
- Ontology publication is separately controlled by `ENABLE_ONTOLOGY_PUBLISH` and is disabled in the Render configuration.

### 4.3 Data/source layer

**Main files:** `semantic_platform/data_source.py`, `data/metadata/`, `data/raw/`, `data/processed/`, `data/fixtures/`, `data/acquired/`.

The source adapter resolves exact filter values against pinned MoSPI metadata, constructs valid source queries, handles page-based retrieval and normalizes source records. Raw responses are retained separately from derived/normalized observations. A source manifest carries the file inventory and checksums for the canonical comparison snapshots.

The newer V3 question dataset is intentionally separate under `data/acquired/mospi_cpi_benchmark_v3/`. It contains the acquisition manifest, merged observations, official item catalogue, external research context, and individual raw page files. It does not replace the canonical ontology, legacy archive or the assignment's saved comparison snapshot.

### 4.4 Semantic model layer

**Main file:** `semantic_platform/models.py`.

Pydantic models define the data contracts for concepts, evidence, relationships, observations, tool calls, agent runs and alternative path summaries. Fields carry identity, type, origin, definitions, status, evidence links and source references. The API and tool registry validate payloads at boundaries rather than trusting untyped dictionaries from clients or optional model output.

### 4.5 Ontology layer

**Main file:** `semantic_platform/ontology.py`; canonical asset: `ontology/cpi_ontology.json`.

The CPI ontology maps the MoSPI metadata hierarchy to stable concept identities. The current canonical model contains **727 concepts, 725 relationships and an evidence catalogue**. Metadata-derived concepts represent the source classification; a small set of manual domain concepts supports explicit hypothesis demonstrations and is distinguished by origin.

Design choices:

1. IDs are deterministic and derived from source dimension/code identity rather than display labels alone.
2. The hierarchy is represented with typed parent/child relationships.
3. Concept origin distinguishes metadata-derived and manual-domain material.
4. Evidence records are first-class and relationships refer to evidence IDs.
5. Validation checks identity, parent references, edge endpoints, allowed relationship semantics and evidence resolution.
6. Candidate generation compares the result against the canonical ontology; it does not automatically publish differences.
7. Proposals are isolated and publication is a separate reviewer-controlled endpoint guarded by configuration.

The ontology is the platform's semantic contract; it is not a replacement for the raw source or a live copy of every observation.

### 4.6 Knowledge graph layer

**Main file:** `semantic_platform/graph.py`; saved export: `data/processed/knowledge_graph.json`.

The graph builder creates a NetworkX directed multigraph. Concepts become nodes; relationships become directed edges keyed by stable relationship IDs. Node and edge attributes preserve concept types, relationship types, classifications, evidence grades, validation state and evidence references.

The traversal implementation is bounded by maximum depth and edge policy. Structural traversal excludes causal hypothesis edges by default. A causal/hypothesis path is only included when explicitly requested. Candidate paths are checked for:

- Correct source and target nodes.
- A valid sequence with one edge per hop.
- Unique, stable edge IDs and matching graph edge keys.
- Correct directed endpoints.
- Known relationship types and consistent classifications.
- Evidence IDs present in the evidence catalogue.
- Exact agreement between each candidate edge and the canonical ontology.
- Successful node-evidence inspection for each path node.

If a candidate fails, the coordinator can inspect another bounded alternative independently; evidence from one rejected path is not reused to validate another. If no path satisfies the contract, the system qualifies, clarifies or refuses rather than rendering an unverified relationship as fact.

### 4.7 Agent and typed-tool layer

**Main files:** `semantic_platform/agents.py`, `semantic_platform/tools.py`.

The term *agent* refers to logical Python roles composed in one FastAPI process. These are not separately hosted autonomous LLM services. The `GraphTraversalAgent` coordinates the workflow. Its helper roles have narrow responsibilities (detailed in Section 5).

`ToolRegistry` registers **15 typed tools**. Each tool declares a Pydantic input model, implementation function and output model. `TypedTool.invoke` validates both input and output and returns a standard result envelope. Tool calls record status, duration, inputs and output summary for the run trace.

The deterministic router maps a request to one of four intents: structural path, causal-hypothesis path, period comparison or unknown. It uses canonical ontology concepts and conservative rules. The optional Gemini mode may suggest allowlisted IDs, but schema validation, allowlist checks and deterministic fallback protect the route.

### 4.8 Bounded CPI V3 query layer

**Main file:** `semantic_platform/cpi_queries.py`; data: `data/acquired/mospi_cpi_benchmark_v3/`.

The V3 PDF introduced twelve concrete benchmark prompts. Rather than introducing unrestricted SQL execution, the project implements twelve allowlisted query templates. A question recognizer maps a known prompt or close wording to Q1–Q12. Each handler filters acquired source-backed records, validates expected row coverage, computes the limited required aggregation and returns a result with source-page evidence and methodology notes.

The public response is an `AgentRun` with a `query_cpi_benchmark` tool-call record, a query result payload, validation state and answer. It is a separate, deterministic path from the seven-role ontology/graph agent workflow. Unsupported language returns to the graph agent, which may answer a supported semantic question or refuse it.

**Important:** the implementation is a bounded template executor over acquired JSON snapshots. It does not create or query a relational `cpi_data` SQL table, generate arbitrary SQL, or prove general NL2SQL accuracy.

**Q3 calculation details:** the engine reads all 43 All India/Combined group rows for matched September 2025 and September 2026 snapshots plus the matching 07.2.2 transport-fuel class row for each September. It excludes Food and beverages groups 01.1–01.3 and household-energy group 04.5. Since transport class 07.2.2 is nested within group 07.2, it subtracts that class's weighted index component from the parent group component and derives the residual non-fuel 07.2 index; it does not drop all of group 07.2 or the whole Transport division. The remaining components are recomputed with their official fixed expenditure weights. The retained weight is 53.03998%; the derived indices are 104.12748 (September 2025) and 108.64137 (September 2026), producing 4.33497% YoY. This is an analyst-defined “food + household energy + personal transport fuel” exclusion proxy, not an official MoSPI Core CPI series or the only possible interpretation of “core”. The faculty prompt does not prescribe a unique exclusion crosswalk, and MoSPI's Expert Group report recommends against publishing an official core measure at this stage.

**Q12 imputation scope:** quarterly rates are arithmetic means of three monthly division-level YoY rates. For each quarter, the Y-flag audit counts the exact division code and its dot-delimited descendants, while excluding sibling prefixes such as `010` when matching `01`. The monthly-detail rows themselves show the exact division roll-ups; their imputation fields are null. Separately, the complete acquired 01/02 hierarchy across All India/Combined January–September contains 1,476 `N`, 774 null and zero `Y` flags. Null is not treated as `N`.

### 4.9 Generic dataset pipeline

**Main directory:** `semantic_platform/generic_dataset/`.

The pipeline accepts bounded CSV/JSON input, profiles columns and values, detects basic data types/roles, creates candidate field/value concepts and relationships, validates the candidate, and builds an in-memory graph. Metadata discovery is deterministic; relationship suggestions may be heuristic; domain semantics remain candidates until reviewed. Public ingestion passes `temporary=True` and does not persist the uploaded data as a durable dataset or mutate the CPI ontology.

### 4.10 Evaluation and observability

**Main files:** `semantic_platform/evaluation.py`, `scripts/verify_source_manifest.py`, `scripts/verify_benchmarks.py`, `tests/`.

Four evaluation regimes are kept distinct:

1. Eight golden semantic-agent scenarios.
2. Four selected assignment CPI fixture tuples.
3. The canonical source-manifest integrity checks.
4. The twelve V3 PDF question templates.

They have different inputs and denominators. A 8/8 golden pass is not an 8/12 PDF score; 4/4 selected fixture matches do not establish general CPI data correctness; a manifest pass proves file integrity relative to the manifest, not the truth of every external interpretation.

## 5. Logical agents — granular responsibilities and calls

### 5.1 `MetadataDiscoveryAgent`

**Purpose:** discover the authoritative dimension/filter catalogue and the shape of the CPI dataset before semantic interpretation.

**First calls:**

1. `fetch_cpi_metadata({})` reads the pinned official metadata snapshot and returns counts and path.
2. `inspect_dataset_schema({})` returns the base year, available dimensions and field counts.

**Output:** metadata summary plus schema.
**Design choice:** use pinned metadata to resolve allowed values; do not invent filter codes or silently infer a taxonomy from row labels.

### 5.2 `OntologyBuilderAgent`

**Purpose:** build a candidate ontology from the pinned source metadata and compare it with the published canonical ontology.

**Call:** `generate_ontology_candidate({})`.
**Output:** candidate validity, in-sync state, candidate/canonical hashes, concept/relationship/evidence counts and added/removed IDs.
**Design choice:** candidate creation and publication are separate. The normal question flow does not auto-publish a changed ontology.

### 5.3 `GraphValidationAgent`

**Purpose:** ensure semantic consistency before graph traversal.

**Calls:** `validate_ontology({})`, then—only when no errors—`build_knowledge_graph({})`.
**Output:** validation report and graph build summary.
**Failure path:** if the ontology has errors, graph building is not attempted and the run is qualified rather than silently continuing.

### 5.4 `WorkflowPlannerAgent`

**Purpose:** choose a bounded sequence after intent classification.

**Inputs:** validated `QuestionIntent` object.
**Branches:**

- Unknown: stop after discovery/candidate checks and refuse or request clarification.
- Period comparison: validate the fixed September–October All India/Combined CPI comparison; describe co-movements only.
- Causal hypothesis: explicitly allow hypothesis edges and require evidence inspection; label the result as a hypothesis.
- Structural path: exclude hypothesis edges, traverse the source-backed ontology and inspect all relevant evidence.

It is a planner role, not an LLM task scheduler or distributed workflow engine.

### 5.5 `CpiMovementAnalysisAgent`

**Purpose:** validate the selected two-period CPI comparison.

**Call:** `compare_cpi_periods({})`.
**Checks:** base year 2024, 13 division entries including the CPI General aggregate, presence of headline September/October observation IDs, and raw-record fingerprints for every period/division.
**Output:** headline change and sorted positive division-level inflation-rate movements.
**Boundary:** these are descriptive movements, not expenditure-weighted contributions or causal drivers.

### 5.6 `EvaluationAgent`

**Purpose:** execute the labelled semantic acceptance suite through the typed workflow.

**Call:** `run_golden_evaluation` (via registry tool).
**Checks:** expected validation type, decision, exact concept path, relationship types, evidence IDs and classifications.
**Output:** pass/fail per case, tool-call/failure counts and suite metrics.
**Boundary:** the eight cases are authored deterministic tests, not a general accuracy estimate.

### 5.7 `GraphTraversalAgent` — coordinator

**Purpose:** coordinate the end-to-end CPI semantic workflow.

**Execution order:**

1. Strip input and reject empty questions.
2. Discover metadata and inspect dataset schema.
3. Generate a candidate ontology and verify it remains valid/in-sync.
4. Classify intent deterministically (or use optional allowlisted Gemini interpretation with fallback).
5. Build a workflow plan.
6. For supported non-comparison intents, validate the canonical ontology and build the graph.
7. Run bounded path search with the correct hypothesis policy.
8. Validate candidate nodes, edges, IDs, endpoints, classifications and evidence.
9. Call `get_node_evidence` for each node on the candidate path.
10. Try bounded alternatives if a candidate path is invalid; keep evidence isolated by candidate.
11. Return answer, qualified hypothesis, clarification or refusal with run state, tool trace and evidence references.

### 5.8 The 15 registered tools

| Tool | Purpose | Validation/output boundary |
|---|---|---|
| `fetch_cpi_metadata` | Read pinned MoSPI filter metadata. | Empty input; dimension counts/source/path. |
| `fetch_cpi_records` | Fetch a filtered CPI slice from MoSPI with page limit. | Allowlisted filter names/values, bounded page size/pages; raw snapshot result. |
| `inspect_dataset_schema` | Report CPI dimensions and available fields. | Empty input; schema/counts. |
| `generate_ontology_candidate` | Build candidate model and compare with canonical model. | Candidate hashes/counts/diff IDs; no publication. |
| `compare_cpi_periods` | Validate September–October All India/Combined comparison. | Pinned data, period and division checks, SHA-256 references. |
| `validate_ontology` | Check concepts, hierarchy, relationships and evidence. | Returns validation errors and counts. |
| `build_knowledge_graph` | Build/export the graph. | Only called after validation passes in the main structural/hypothesis flow. |
| `find_graph_paths` | Search bounded graph paths. | Source/target IDs, max depth 1–12, hypothesis toggle. |
| `get_node_evidence` | Inspect one concept and its incident relationships. | Node ID; evidence-linked neighbourhood. |
| `validate_cpi_record` | Normalize and validate one CPI observation. | Record + source URL; typed observation and release-status note. |
| `generate_ontology_proposal` | Create an isolated proposed ontology update. | Concept/relationship input; pending-review proposal. |
| `compare_ontology_versions` | Compare stored ontology version with current. | Semver-like version string; added/removed/changed concepts. |
| `traverse_graph` | Alternate safe traversal interface. | Same bounded input/output contract as path search. |
| `validate_relationship` | Validate a proposed relationship. | Relationship schema, known concepts, taxonomy and evidence. |
| `run_golden_evaluation` | Run the eight labelled semantic cases. | Per-case checks, metrics and result note. |

## 6. Eight-stage platform workflow

The main CPI/reference workflow is presented as eight logical stages:

1. **Source discovery:** inspect the MoSPI API contract, pinned metadata and filter vocabulary.
2. **Metadata extraction:** resolve dimensions, geography, sector, month, division and hierarchy codes.
3. **Observation capture and validation:** retrieve/page source records, save raw responses, normalize observations and retain provenance.
4. **Concept generation:** map official dimensions and category hierarchy to stable concept identities.
5. **Relationship discovery:** create typed parent-child and domain relationships with source evidence; keep heuristic/manual hypotheses distinct.
6. **Ontology validation and governance:** validate IDs/endpoints/evidence and preview candidate changes; publication remains a separate reviewed action.
7. **Graph construction:** build the directed MultiDiGraph from the validated ontology.
8. **Traversal and evidence-based response:** classify question intent, plan tool calls, search bounded paths, revalidate edges/nodes and return the appropriate answer type.

The V3 query-template path is related to the data/source layer but has its own flow: recognized prompt → allowlisted query ID → acquired records/catalogue → bounded calculation/coverage check → source-hash references → result and limitations.

## 7. V3 CPI data acquisition and source integrity

### 7.1 Dataset layout

`data/acquired/mospi_cpi_benchmark_v3/` is a separate acquisition area with:

- `manifest.json`: query definitions, request filters, pagination, per-page metadata/hashes and catalogue metadata.
- `observations.json`: deduplicated records with query-source and source-page lineage.
- `metadata_item_catalogue.json`: official Item-level taxonomy snapshot.
- `external_research_context.json`: dated contextual source register for Q10/Q11, with claim and limitations.
- `pages/`: raw page JSON files preserving retrieval metadata, request parameters and the original API response.

### 7.2 Acquired coverage

The manifest records **17 targeted query sets, 149 source pages and 13,423 unique merged observations**. The raw pages were independently checked against manifest SHA-256 digests; the observations and catalogue file hashes also pass. Query record totals sum to 13,725 before deduplication.

The 17 query sets cover headline Rural September 2026; Urban Food August 2026; All India Combined divisions and group weights for Q3; transport-fuel class records for the core proxy; state combined headline ranking; all-state Rural Food comparison; all-division Rural/Urban spread; Tamil Nadu monthly Combined headline series; Urban Food item-level July records; Kerala May–October housing/energy and fuel components; Tamil Nadu/Karnataka Food hierarchy Q3; All India Combined division codes 01/02 Q1–Q3; and the Item catalogue.

### 7.3 Provenance rules

- Do not overwrite the canonical assignment snapshots to create new benchmark coverage.
- Preserve raw page files, request filters, page number, source URL, record count and SHA-256.
- Keep the new acquisition manifest separate from the canonical `data/metadata/source_manifest.json`.
- Distinguish source data, normalized rows, derived aggregates and external context.
- A page hash proves the acquired file matches its recorded digest; it does not prove the source's economic interpretation.
- The acquisition uses current MoSPI CPI series and is a dated snapshot. It is not automatically refreshed on each page load.

## 8. Design decisions and rationale

### 8.1 Deterministic-first intent routing

Statistical questions are sensitive to ambiguous dimensions. A model may suggest a concept route, but the final system must use allowed ontology IDs and validated evidence. Deterministic routing makes expected behaviour repeatable and testable; optional Gemini is a convenience, not the semantic authority.

### 8.2 Evidence-labelled ontology and graph

The ontology makes meaning explicit; the graph makes those relationships traversable. A graph path is not trusted merely because an algorithm found it. Each edge must match the canonical relationship and resolve evidence. Structural edges and causal hypotheses use distinct classifications and default traversal policies.

### 8.3 Candidate-before-publication governance

Metadata can change. The project generates a candidate and compares its hash/counts with the canonical model rather than silently changing a published ontology. Proposal preview and publication are separate operations. The public Render configuration disables publication.

### 8.4 Bounded query templates instead of arbitrary SQL

The V3 query set is finite and has known filters, result dimensions and coverage expectations. Explicit handlers are easier to verify and safer than accepting arbitrary generated SQL against an unreviewed schema. The trade-off is limited wording coverage and no general query generation.

### 8.5 Generic datasets are isolated

The CSV/JSON workbench is deliberately temporary and namespaced. A candidate graph can be inspected without inserting uploaded concepts into the CPI ontology or treating heuristic relationships as validated domain rules.

### 8.6 Honest progress and answer states

The backend returns a complete `AgentRun`; it does not stream tool events. The UI therefore shows real request states and progress messages but does not fabricate tool-by-tool streaming. Result labels distinguish validation, partial coverage, hypotheses and refusals.

## 9. API surface and runtime

### 9.1 Primary endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Health, deterministic/model mode, provider, base year and feature flags. |
| GET | `/api/overview` | Main counts and platform summary. |
| GET | `/api/metadata` | Pinned MoSPI filter metadata. |
| GET | `/api/ontology` | Canonical concept/relationship/evidence model. |
| GET | `/api/graph` | Saved graph export. |
| GET | `/api/observations` | Saved live/benchmark observations. |
| GET | `/api/observations/division-comparison` | Validated September–October 2026 division comparison. |
| GET | `/api/sources` | Source manifest and provenance inventory. |
| POST | `/api/agent/run` | Run a recognized V3 template or the semantic graph-agent fallback. |
| GET | `/api/cpi/benchmark/evaluation` | Evaluate and classify all 12 V3 templates. |
| GET | `/api/evaluation` | Eight golden semantic cases. |
| GET | `/api/evaluation/benchmarks` | Four assignment fixture comparisons. |
| GET | `/api/tools` | Tool descriptions and JSON schemas. |
| POST | `/api/datasets/ingest` | Temporary CSV/JSON candidate profile and graph. |
| GET | `/api/datasets/{dataset_key}` | Retrieve a local saved dataset profile if present. |
| POST | `/api/proposals/preview` | Validate a proposed ontology change. |
| POST | `/api/proposals/publish` | Reviewer-gated publication when enabled. |

Unknown `/api` paths return JSON 404; the final SPA fallback only serves frontend routes and assets.

### 9.2 Local development

Typical local ports:

| Port | Process | Role |
|---:|---|---|
| 3000 | Vite | React development server. |
| 8001 | Uvicorn | FastAPI API server. |
| 4173 | Vite preview | Production bundle preview with the `/api` proxy. |

Run the helper from the web-demo root: `scripts/run-web-api.ps1`. Then run `npm ci` and `npm run dev` from `web-ui/`. The helper uses the Python 3.11 interpreter available in the sibling original project's virtual environment, but imports the current web-demo checkout because the working directory is the web-demo root. Do not edit the sibling original project.

### 9.3 Docker/Render intent

The multi-stage Dockerfile uses Node 22 Alpine to run the React build, then Python 3.11 slim to install `requirements-web.txt`, copy backend code/data and serve the SPA from FastAPI. The container listens on `${PORT:-10000}`. `render.yaml` declares the Docker service, `/api/health` health check, deterministic provider and disabled ontology publication. A Git-based build requires the repository root as Docker context and `Dockerfile` as the Dockerfile path. The separate V3 acquisition is a runtime dependency; its 149 page files and supporting JSON files are explicitly unignored in `.gitignore` so they are present in Git-based build contexts.

The Dockerfile includes the new acquired V3 JSON/page tree plus the fourteen exact raw pages needed by the canonical September–October comparison validator and the required archive asset. The Render service's actual configured root directory, Dockerfile path, deployed commit and build logs are not available from the repository; dashboard confirmation is required. A real Docker build was not run in the current environment because the Docker Desktop Linux engine was unavailable. A source/package audit is not the same as a successful image build.

## 10. Security, operations and persistence limitations

- No application login, user identity or authenticated reviewer permissions are implemented.
- Reviewer text is acknowledgement, not cryptographically authenticated identity.
- Ontology publication is disabled by default in the public Render configuration.
- Public dataset ingestion is temporary; don't rely on it to provide persistent file storage.
- Rate/upload guards are process-local, not a shared distributed rate limiter.
- Render container storage is not a durable database/object store.
- No Redis, Postgres, vector database or managed graph database is required by the current application.
- The optional model provider requires an external key; deterministic operation does not.
- Do not place API keys in frontend bundles, prompts committed to source, logs or uploaded examples.
- External research is stored as dated context with limitations; it is not a continuous verified news feed.

## 11. Local verification status recorded for this checkout

The following checks were run against the current local worktree during the audit (2026-12-23):

| Check | Result | Meaning |
|---|---:|---|
| Focused V3 query tests | 28 passed | Query identification, filters, results, methodology/coverage checks and exact/dotted code-prefix regression. |
| Focused API tests | 27 passed | HTTP routes, upload diagnostics, V3 evaluation route and SPA/API fallback contracts. |
| Full Python test suite after production-fallback regressions | 183 passed in 19.66s | Complete post-change suite, including V3 route and JSON fallback regressions. |
| Frontend Vite build | Passed | Latest build: Vite 8.4.5; CSS 46.08 kB; JS 325.08 kB. |
| Original source-manifest verifier | 69 entries passed | Protected canonical source inventory/checksums. |
| Assignment fixture verifier | 4/4 passed | Four selected reference tuples; October records are marked provisional in the saved fixture. |
| V3 acquisition hash audit | 17 sets / 149 pages passed | Every acquired page and the merged observations/catalogue matched manifest hashes. |
| Current-source API smoke | Passed in isolated API/runtime simulation | Health, 12-question evaluation, 8/8 golden API, 9/3 V3 classification, Q12 and unknown API 404 were checked. |
| Public Render small CSV | HTTP 200, two rows | A recent tiny upload passed; an earlier 500 is not reproduced but its root cause is unknown. |
| Docker image build | Not run | Docker Desktop Linux engine unavailable. |
| Browser acceptance of same-origin preview | Passed | Fresh Playwright run after the API fallback fix: Q11 query returned 42 records and seven source pages; two-row CSV candidate ingestion built isolated concepts/relationships/graph; 390px viewport had no horizontal overflow; browser errors and failed requests were empty. Earlier JSON upload and broader Q1/Q3/Q12/evaluation checks remain recorded in the prior acceptance run. |
| Production-layout simulation | Passed | Fresh temporary runtime tree copied the runtime assets and validated 149 V3 pages / 13,423 unique rows; root, health, overview, comparison, tools, golden, assignment and V3 endpoints returned expected content types; V3 12/9/3/0, golden 8/8, assignment 4/4; unknown API and JSON-Accept fallback both returned JSON 404; temporary tree cleaned. This is not a Docker build. |

This is a dated local-worktree verification record from 23 December 2026. It is not evidence that public Render is running this source revision. The deployment diagnosis on that date found the public `/openapi.json` missing the V3 evaluation path while `/api/cpi/benchmark/evaluation` and `/api/agent/run` returned `200 text/html`; current public asset hashes also differ from the local Vite build. This is consistent with an older/misconfigured deployed source revision. The repository-side cause found here is that the V3 runtime acquisition was absent from Git's visible tree; `.gitignore` now explicitly includes it. The current worktree now exposes the 153 acquisition files (149 pages plus four supporting files). The Render dashboard's deployed commit and Docker context remain unverified. Rebuild and public route verification remain outstanding; no deployment was performed.

## 12. Future roadmap

1. **General query execution:** introduce a governed relational store or query service with a documented schema, parameterized SQL, a query planner/validator and explicit cost/row limits.
2. **True NL2SQL:** add schema-grounded SQL generation, AST validation, allowlisted tables/columns, read-only execution, query explanations and result provenance; benchmark beyond the fixed twelve prompts.
3. **Q10 hybrid retrieval:** integrate Kerala State Planning Board economic reviews, KSERC/KSEB tariff notices, transport/LPG source bulletins and RBI material with dated retrieval, relevance scoring, citation preservation and claim/limitation extraction.
4. **Q11 supply evidence:** acquire matched daily/weekly AGMARKNET price and arrival data, state/district/commodity crosswalks and official rainfall/weather observations; only estimate relationships after aligned time/location coverage and confounder review.
5. **Core inflation definition:** allow an explicitly approved methodology choice (food groups, household energy, transport fuels) and publish alternate series side by side, rather than implying one official definition.
6. **Broader imputation checks:** acquire the full required period and geography and report Y/N/null counts by hierarchy level, not only the two division roll-ups.
7. **Persistent storage:** add a managed database/object store, migration policy, source versioning and durable job history if the application moves beyond a demonstration.
8. **Authentication and governance:** implement authenticated users, reviewer roles, audit trails, signed approvals and per-user rate limits before enabling ontology publication.
9. **Monitoring and release operations:** structured logs, correlation IDs end-to-end, health/readiness probes, request-size metrics, memory observation and automated deployment smoke tests.
10. **Independent expected outputs:** create faculty-reviewed expected result fixtures with date, release status, rounding rule, SQL/reference query, provenance and coverage assertions for every PDF question.

## 13. Key source files

| Concern | Source |
|---|---|
| React entry/UI/style | `web-ui/src/main.jsx`, `web-ui/src/App.jsx`, `web-ui/src/styles.css` |
| API and routes | `semantic_platform/api.py` |
| Source client and normalization | `semantic_platform/data_source.py` |
| Domain models | `semantic_platform/models.py` |
| Ontology generation/validation/governance | `semantic_platform/ontology.py`, `ontology/cpi_ontology.json` |
| Graph construction/traversal | `semantic_platform/graph.py`, `data/processed/knowledge_graph.json` |
| Deterministic router and seven logical roles | `semantic_platform/agents.py` |
| Typed tools | `semantic_platform/tools.py` |
| V3 bounded question engine | `semantic_platform/cpi_queries.py` |
| Generic upload pipeline | `semantic_platform/generic_dataset/` |
| Golden cases | `semantic_platform/evaluation.py` |
| V3 question PDF/text | `reports/MoSPI_CPI_NL2SQL_Student_Questions-v3.pdf`, `.txt` |
| V3 acquired sources | `data/acquired/mospi_cpi_benchmark_v3/` |
| Tests | `tests/` |
| Container/Render config | `Dockerfile`, `render.yaml`, `requirements-web.txt`, `web-ui/package.json` |

---

**Interpretation rule:** where a source-backed observation is available, state the exact filter/period and cite its local source evidence; where a custom calculation is used, name the formula and assumptions; where external evidence or alignment is missing, mark the result partial. Never turn a metadata category, a hypothesis edge or a passing deterministic test into an unsupported statistical claim.
