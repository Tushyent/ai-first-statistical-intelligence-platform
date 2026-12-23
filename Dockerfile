# Multi-stage build: compile the Vite SPA and serve it with FastAPI.
FROM node:22-alpine AS web-build
WORKDIR /build/web-ui
COPY web-ui/package*.json ./
RUN npm ci
COPY web-ui/ ./
RUN npm run build

FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements-web.txt ./requirements-web.txt
RUN pip install --no-cache-dir -r requirements-web.txt
COPY semantic_platform ./semantic_platform
COPY ontology/cpi_ontology.json ./ontology/cpi_ontology.json
COPY data/metadata ./data/metadata
COPY data/processed ./data/processed
COPY data/fixtures ./data/fixtures
# Separate, content-addressed MoSPI acquisition for the 12-question NL2SQL
# benchmark. This does not replace the canonical CPI snapshots or manifest.
COPY data/acquired/mospi_cpi_benchmark_v3/observations.json ./data/acquired/mospi_cpi_benchmark_v3/observations.json
COPY data/acquired/mospi_cpi_benchmark_v3/manifest.json ./data/acquired/mospi_cpi_benchmark_v3/manifest.json
COPY data/acquired/mospi_cpi_benchmark_v3/metadata_item_catalogue.json ./data/acquired/mospi_cpi_benchmark_v3/metadata_item_catalogue.json
COPY data/acquired/mospi_cpi_benchmark_v3/external_research_context.json ./data/acquired/mospi_cpi_benchmark_v3/external_research_context.json
COPY data/acquired/mospi_cpi_benchmark_v3/pages ./data/acquired/mospi_cpi_benchmark_v3/pages
# The pinned September/October comparison validates every preserved raw page
# against source_manifest.json. Include the exact 14 pages referenced by that
# comparison; without them the public comparison and G08 evaluation fail.
COPY data/raw/cpi_api_page_1_5e372c14c26a.json ./data/raw/cpi_api_page_1_5e372c14c26a.json
COPY data/raw/cpi_api_page_2_99703813260c.json ./data/raw/cpi_api_page_2_99703813260c.json
COPY data/raw/cpi_api_page_3_78d8c57cebd1.json ./data/raw/cpi_api_page_3_78d8c57cebd1.json
COPY data/raw/cpi_api_page_4_3e8297f69ad1.json ./data/raw/cpi_api_page_4_3e8297f69ad1.json
COPY data/raw/cpi_api_page_5_e7256e540d3b.json ./data/raw/cpi_api_page_5_e7256e540d3b.json
COPY data/raw/cpi_api_page_6_d8d3bcae4620.json ./data/raw/cpi_api_page_6_d8d3bcae4620.json
COPY data/raw/cpi_api_page_7_cbaf55401d21.json ./data/raw/cpi_api_page_7_cbaf55401d21.json
COPY data/raw/cpi_api_page_1_ea5954d50266.json ./data/raw/cpi_api_page_1_ea5954d50266.json
COPY data/raw/cpi_api_page_2_b52d41743a96.json ./data/raw/cpi_api_page_2_b52d41743a96.json
COPY data/raw/cpi_api_page_3_f5e99c753a2f.json ./data/raw/cpi_api_page_3_f5e99c753a2f.json
COPY data/raw/cpi_api_page_4_11a7dc196767.json ./data/raw/cpi_api_page_4_11a7dc196767.json
COPY data/raw/cpi_api_page_5_22a2afe91fa5.json ./data/raw/cpi_api_page_5_22a2afe91fa5.json
COPY data/raw/cpi_api_page_6_1409b51a1e49.json ./data/raw/cpi_api_page_6_1409b51a1e49.json
COPY data/raw/cpi_api_page_7_d38d095a280b.json ./data/raw/cpi_api_page_7_d38d095a280b.json
COPY data/archive/cpi_division_comparison_2026_sep_oct_legacy_20261207.json ./data/archive/cpi_division_comparison_2026_sep_oct_legacy_20261207.json
COPY web-ui/package.json ./web-ui/package.json
COPY --from=web-build /build/web-ui/dist ./web-ui/dist
EXPOSE 10000
CMD ["sh", "-c", "uvicorn semantic_platform.api:app --host 0.0.0.0 --port ${PORT:-10000}"]
