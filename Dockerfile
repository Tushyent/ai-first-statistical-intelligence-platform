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
COPY web-ui/package.json ./web-ui/package.json
COPY --from=web-build /build/web-ui/dist ./web-ui/dist
EXPOSE 10000
CMD ["sh", "-c", "uvicorn semantic_platform.api:app --host 0.0.0.0 --port ${PORT:-10000}"]
