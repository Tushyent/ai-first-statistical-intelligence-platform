# AI-First Statistical Intelligence Platform — Documentation Pack

This folder contains the submission-facing documentation and benchmark evidence for the React + FastAPI AI-First Statistical Intelligence Platform. It is a documentation pack, not a copy of the full source repository. The full working application remains in the parent workspace.

## Main documents

1. `docs/PROJECT_TECHNICAL_DOCUMENTATION.md` — complete project goals, architecture, design choices, layers, seven logical agent roles, 15 tools, APIs, deployment model, boundaries and roadmap.
2. `docs/PROJECT_EVALUATION_AND_BENCHMARK_REPORT.md` — four assignment reference values, all eight golden semantic examples with their tool calls, and question-by-question evaluation of the faculty's twelve V3 prompts.
3. `docs/MOSPI_PDF_EVALUATION_MATRIX.md` — compact current mapping of all twelve V3 questions and classification.
4. `docs/HARDCODING_AND_DETERMINISM_AUDIT.md` — disclosure of deterministic routes, bounded templates, hard-coded scope and unsupported capabilities.

## Faculty reference and regression evidence

- `MoSPI_CPI_NL2SQL_Student_Questions-v3.pdf` and `.txt` — supplied benchmark requirement (12 questions).
- `test_cpi_queries.py` — focused regression tests for the twelve query handlers, including Q3 methodology and Q12 code-prefix/imputation scope.

## Current evaluation snapshot

- V3 faculty benchmark templates: **9 supported, 3 partial, 0 unsupported**. Partial cases: Q3 (analyst-defined exclusion proxy, not official core CPI), Q10 (context register is not measured welfare impact), and Q11 (no matched mandi price/arrival panel or causal identification).
- Golden semantic workflow: **8/8** authored cases.
- Assignment CPI fixture tuples: **4/4**.
- V3 acquisition: **17 query sets, 149 raw pages, 13,423 deduplicated observations**, with recorded hashes verified locally.
- Current Python test suite: **181 passed**; focused V3 query suite: **28 passed**.

The V3 engine uses bounded deterministic templates over a pinned official-data acquisition. It is not a general SQL engine or unrestricted NL2SQL system. The local test/build/simulation results in the documents do not prove the public Render service is updated. No push or deployment is included in this pack.
