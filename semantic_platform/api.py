from __future__ import annotations

import json
import logging
import os
import time
from uuid import uuid4
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .agents import GraphTraversalAgent
from .evaluation import run_golden_evaluation, verify_benchmarks
from .ontology import publish_ontology_update
from .tools import ToolRegistry
from .generic_dataset import DatasetPipeline, DatasetValidationError
from .cpi_queries import CpiBenchmarkQueryEngine

ROOT = Path(__file__).resolve().parents[1]
PUBLISH_ENABLED = os.getenv("ENABLE_ONTOLOGY_PUBLISH", "false").strip().lower() in {"1", "true", "yes"}
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)
registry = ToolRegistry(ROOT)
agent = GraphTraversalAgent(registry)
benchmark_query_engine = CpiBenchmarkQueryEngine(ROOT)
generic_pipeline = DatasetPipeline(ROOT)
_UPLOAD_CALLS: dict[str, list[float]] = {}
MAX_MULTIPART_REQUEST_BYTES = 8 * 1024 * 1024 + 64 * 1024

app = FastAPI(title="AI-First Statistical Intelligence Platform API", version="0.2.0", description="CPI benchmark workspace and domain-neutral tabular semantic pipeline")
allowed_origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


@app.middleware("http")
async def public_demo_guard(request: Request, call_next):
    """Keep the public review demo read-only for canonical ontology governance."""
    if request.url.path == "/api/datasets/ingest":
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_MULTIPART_REQUEST_BYTES:
                    return JSONResponse(status_code=413, content={"detail": "Multipart upload exceeds the request-size limit."})
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
        elif request.method == "POST":
            # Without a declared size we cannot safely accept an anonymous
            # multipart upload on the constrained public demo.
            return JSONResponse(status_code=411, content={"detail": "Content-Length is required for dataset uploads."})
    if request.url.path == "/api/proposals/publish" and not PUBLISH_ENABLED and request.client and request.client.host not in {"127.0.0.1", "::1", "testclient"}:
        return JSONResponse(status_code=403, content={"detail": "Ontology publication is disabled on this public deployment."})
    return await call_next(request)


async def local_only_guard(request: Request, call_next):
    """Retained compatibility guard for local-only deployments/tests."""
    client_host = request.client.host if request.client else ""
    if client_host not in {"127.0.0.1", "::1", "testclient"}:
        return JSONResponse(status_code=403, content={"detail": "This endpoint is restricted to loopback access."})
    return await call_next(request)


class AgentQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=500)

    @field_validator("question")
    def validate_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question must not be blank")
        return value


class ProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concept: dict[str, Any]
    relationships: list[dict[str, Any]] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_candidate_payloads(self):
        from .models import Concept, Relationship

        if len(json.dumps(self.concept, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > 65536:
            raise ValueError("Concept candidate exceeds the 64 KiB request limit")
        Concept.model_validate(self.concept)
        for candidate in self.relationships:
            if len(json.dumps(candidate, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > 65536:
                raise ValueError("Relationship candidate exceeds the 64 KiB request limit")
            Relationship.model_validate(candidate)
        return self


class PublishProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal: dict[str, Any]
    reviewer: str = Field(min_length=2, max_length=100, pattern=r".*\S.*")
    approved: bool

    @field_validator("proposal")
    @classmethod
    def validate_proposal_shape(cls, proposal: dict[str, Any]) -> dict[str, Any]:
        required = {
            "proposal_id", "base_concept_count", "base_version", "new_concepts", "conflicts",
            "base_relationship_count", "new_relationships", "relationship_conflicts", "requires_human_approval", "status",
        }
        missing = required - set(proposal)
        if missing:
            raise ValueError(f"proposal is missing required fields: {', '.join(sorted(missing))}")
        if proposal.get("status") != "pending_review":
            raise ValueError("proposal status must be pending_review")
        for key in ("new_concepts", "conflicts", "new_relationships", "relationship_conflicts"):
            if not isinstance(proposal[key], list) or len(proposal[key]) > 100:
                raise ValueError(f"proposal {key} must be an array with at most 100 entries")
        encoded_size = len(json.dumps(proposal, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        if encoded_size > 512 * 1024:
            raise ValueError("proposal exceeds the 512 KiB request limit")
        if proposal.get("base_relationship_count") is not None and (
            isinstance(proposal["base_relationship_count"], bool)
            or not isinstance(proposal["base_relationship_count"], int)
            or proposal["base_relationship_count"] < 0
        ):
            raise ValueError("proposal base_relationship_count must be a non-negative integer")
        if isinstance(proposal["base_concept_count"], bool) or not isinstance(proposal["base_concept_count"], int) or proposal["base_concept_count"] < 0:
            raise ValueError("proposal base_concept_count must be a non-negative integer")
        if not isinstance(proposal["proposal_id"], str) or not proposal["proposal_id"].strip():
            raise ValueError("proposal_id must be a non-empty string")
        if not isinstance(proposal["base_version"], str) or not proposal["base_version"].strip():
            raise ValueError("proposal base_version must be a non-empty string")
        if isinstance(proposal["base_relationship_count"], bool) or not isinstance(proposal["base_relationship_count"], int) or proposal["base_relationship_count"] < 0:
            raise ValueError("proposal base_relationship_count must be a non-negative integer")
        if not isinstance(proposal["requires_human_approval"], bool) or proposal["requires_human_approval"] is not True:
            raise ValueError("proposal must explicitly require human approval")
        return proposal


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "mode": agent.router.mode, "provider": agent.router.provider,
            "model": agent.router.model if agent.router.provider == "gemini" else "deterministic-router",
            "base_year": 2024, "default_dataset": "cpi", "generic_tabular_pipeline": True,
            "ontology_publish_enabled": PUBLISH_ENABLED}


@app.post("/api/datasets/ingest")
async def ingest_dataset(request: Request, file: UploadFile = File(...), dataset_name: str | None = Form(default=None)) -> dict[str, Any]:
    """Create an isolated, review-required semantic candidate for a tabular upload."""
    filename = Path(file.filename or "upload.csv").name
    request_id = uuid4().hex[:12]
    caller = request.client.host if request.client else "unknown"
    payload_size: int | None = None
    try:
        # Best-effort per-process upload cap for the unauthenticated review demo.
        # A production deployment should enforce a shared proxy-level rate limit.
        now = time.monotonic()
        active = [stamp for stamp in _UPLOAD_CALLS.get(caller, []) if now - stamp < 60]
        if len(active) >= 5:
            raise HTTPException(status_code=429, detail="Upload limit reached. Try again in a minute.")
        active.append(now)
        _UPLOAD_CALLS[caller] = active
        payload = await file.read(8 * 1024 * 1024 + 1)
        payload_size = len(payload)
        if len(payload) > 8 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Dataset exceeds the 8 MiB upload limit.")
        return generic_pipeline.process(filename, payload, dataset_name, temporary=True)
    except HTTPException:
        raise
    except DatasetValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception(
            "Generic dataset ingestion failed request_id=%s caller=%s filename=%s payload_bytes=%s",
            request_id, caller, filename, payload_size,
        )
        raise HTTPException(
            status_code=500,
            detail=f"Dataset processing failed (reference {request_id}). Check the matching server log entry.",
            headers={"X-Request-ID": request_id},
        ) from exc
    finally:
        await file.close()


@app.get("/api/datasets/{dataset_key}")
def read_dataset(dataset_key: str) -> dict[str, Any]:
    """Read an already generated local profile; public temporary uploads are not retained."""
    if not dataset_key.isalnum() or len(dataset_key) != 12:
        raise HTTPException(status_code=404, detail="Dataset not found")
    path = ROOT / "data" / "datasets" / dataset_key / "dataset_profile.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Dataset not found")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/overview")
def overview() -> dict[str, Any]:
    ontology = json.loads((ROOT / "ontology/cpi_ontology.json").read_text(encoding="utf-8"))
    live_path = ROOT / "data/processed/cpi_live_benchmark_observations.json"
    if not live_path.exists():
        live_path = ROOT / "data/processed/cpi_live_observations.json"
    processed = json.loads(live_path.read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "data/metadata/source_manifest.json").read_text(encoding="utf-8"))
    graph = json.loads((ROOT / "data/processed/knowledge_graph.json").read_text(encoding="utf-8"))
    return {"base_year": 2024, "dataset": "MoSPI CPI", "live_observations": len(processed["observations"]),
            "concepts": len(ontology["concepts"]), "relationships": len(ontology["relationships"]),
            "graph_nodes": len(graph["nodes"]), "graph_edges": len(graph["edges"]),
            "ontology_version": ontology["version"], "last_retrieved_at": manifest["retrieved_at"],
            "source_kind": "live_api_snapshot"}


@app.get("/api/metadata")
def metadata() -> dict[str, Any]:
    return json.loads((ROOT / "data/metadata/cpi_filter_metadata.json").read_text(encoding="utf-8"))["data"][0]


@app.get("/api/ontology")
def ontology() -> dict[str, Any]:
    return json.loads((ROOT / "ontology/cpi_ontology.json").read_text(encoding="utf-8"))


@app.get("/api/graph")
def graph() -> dict[str, Any]:
    return json.loads((ROOT / "data/processed/knowledge_graph.json").read_text(encoding="utf-8"))


@app.get("/api/observations")
def observations(source: str = "live", limit: int = 100) -> dict[str, Any]:
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=422, detail="limit must be 1–500")
    if source not in {"live", "benchmark"}:
        raise HTTPException(status_code=422, detail="source must be 'live' or 'benchmark'")
    path = ROOT / ("data/fixtures/assignment_benchmark.json" if source == "benchmark" else "data/processed/cpi_live_benchmark_observations.json")
    if source == "live" and not path.exists():
        path = ROOT / "data/processed/cpi_live_observations.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {"source_kind": payload.get("source_kind"), "as_of": payload.get("as_of"), "total": len(payload["observations"]), "observations": payload["observations"][:limit]}


@app.get("/api/observations/division-comparison")
def division_comparison() -> dict[str, Any]:
    result = registry.invoke("compare_cpi_periods", {})
    if not result.ok:
        raise HTTPException(status_code=503, detail=f"Live CPI comparison is unavailable or failed validation: {result.error}")
    return result.data


@app.get("/api/sources")
def sources() -> dict[str, Any]:
    return json.loads((ROOT / "data/metadata/source_manifest.json").read_text(encoding="utf-8"))


@app.post("/api/agent/run")
def run_agent(request: AgentQuestion) -> dict[str, Any]:
    try:
        benchmark_result = benchmark_query_engine.answer(request.question)
        if benchmark_result is not None:
            return benchmark_result
        return agent.run(request.question).model_dump(mode="json")
    except Exception as exc:
        logger.exception("Agent run failed")
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/cpi/benchmark/evaluation")
def cpi_benchmark_evaluation() -> dict[str, Any]:
    try:
        return benchmark_query_engine.evaluate()
    except Exception as exc:
        logger.exception("CPI benchmark evaluation failed")
        raise HTTPException(status_code=500, detail="CPI benchmark evaluation could not be completed") from exc


@app.get("/api/evaluation")
def evaluation() -> dict[str, Any]:
    return run_golden_evaluation(ROOT)


@app.get("/api/evaluation/benchmarks")
def benchmarks() -> dict[str, Any]:
    return verify_benchmarks(ROOT / "data/fixtures/assignment_benchmark.json")


@app.get("/api/tools")
def tools() -> dict[str, Any]:
    return {"tools": registry.describe()}


@app.post("/api/proposals/preview")
def proposal_preview(request: ProposalRequest) -> dict[str, Any]:
    from .models import Concept, Relationship
    from .ontology import propose_metadata_update
    ontology_payload = json.loads((ROOT / "ontology/cpi_ontology.json").read_text(encoding="utf-8"))
    incoming = Concept.model_validate(request.concept)
    if len(incoming.model_dump_json()) > 16384:
        raise HTTPException(status_code=413, detail="Concept proposal exceeds the 16 KiB limit")
    current = [Concept.model_validate(x) for x in ontology_payload["concepts"]]
    current_relationships = [Relationship.model_validate(x) for x in ontology_payload["relationships"]]
    incoming_relationships = [Relationship.model_validate(x) for x in request.relationships]
    return propose_metadata_update(
        current, [incoming], ontology_payload.get("version", "1.0.0"),
        current_relationships=current_relationships,
        incoming_relationships=incoming_relationships,
    )


@app.post("/api/proposals/publish")
def proposal_publish(request: PublishProposalRequest) -> dict[str, Any]:
    try:
        # Treat the client-supplied proposal as untrusted. Validate its full
        # concept payload before the publication function touches any files.
        from .models import Concept, Relationship
        proposal = request.proposal
        if proposal.get("status") != "pending_review" or not isinstance(proposal.get("new_concepts"), list):
            raise ValueError("Malformed ontology proposal")
        for candidate in proposal["new_concepts"]:
            Concept.model_validate(candidate)
        if not isinstance(proposal.get("new_relationships", []), list):
            raise ValueError("Malformed proposed relationship collection")
        for candidate in proposal.get("new_relationships", []):
            Relationship.model_validate(candidate)
        return publish_ontology_update(ROOT, request.proposal, request.reviewer, request.approved)
    except (PermissionError, ValueError, FileExistsError, ValidationError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc



# In production the Docker build places the React production bundle here.
_WEB_DIST = ROOT / "web-ui" / "dist"
if (_WEB_DIST / "index.html").is_file():
    @app.get("/{ui_path:path}", include_in_schema=False)
    def serve_react_app(ui_path: str, request: Request):
        # Never let an unregistered API URL fall through to the SPA shell.
        # A JSON client must receive a real 404 rather than HTTP 200 + HTML.
        if ui_path == "api" or ui_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = (_WEB_DIST / ui_path).resolve()
        if candidate.is_file() and _WEB_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        # A missing route requested as JSON is not a client-side navigation.
        # Fail closed rather than returning index.html to fetch() consumers.
        accept = request.headers.get("accept", "")
        if "application/json" in accept.lower() or ui_path.startswith("api-"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        if not Path(ui_path).suffix:
            return FileResponse(_WEB_DIST / "index.html")
        raise HTTPException(status_code=404, detail="Asset not found")
