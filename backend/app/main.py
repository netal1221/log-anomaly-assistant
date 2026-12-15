"""FastAPI application entrypoint, REST API endpoints, and WebSocket stream handler."""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .anomaly_detector import ZScoreAnomalyDetector
from .assistant import IncidentAssistant
from .config import IS_VERCEL, DetectorSettings
from .database import Database
from .log_parser import normalize_message
from .log_stream import RealTimeLogEngine
from .vector_store import VectorKnowledgeBase


class IngestRequest(BaseModel):
    lines: list[str] = Field(..., min_length=1, max_length=200)


class IncidentUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(OPEN|INVESTIGATING|RESOLVED)$")
    resolution_notes: str | None = None
    feedback_helpful: int | None = Field(default=None, ge=0, le=1)
    save_as_runbook: bool = False
    runbook_title: str | None = None


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


class SimulatorConfigRequest(BaseModel):
    simulator_running: bool | None = None
    scenario: str | None = None
    rate_per_sec: float | None = Field(default=None, ge=0.5, le=20.0)


class BurstRequest(BaseModel):
    scenario: str = "db_pool_spike"
    count: int = Field(default=12, ge=1, le=50)


class RunbookCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=120)
    category: str = Field(default="Custom", min_length=2, max_length=60)
    severity_hint: str = Field(default="HIGH", pattern="^(MEDIUM|HIGH|CRITICAL)$")
    error_pattern: str = Field(..., min_length=5, max_length=600)
    root_cause: str = Field(..., min_length=5, max_length=800)
    fix_steps: list[str] = Field(..., min_length=1, max_length=15)
    prevention: str = Field(default="", max_length=500)


class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=12)


def _slugify(text: str, max_len: int = 40) -> str:
    """Create a URL- and ID-safe lowercase slug."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:max_len]


class AppContainer:
    def __init__(self) -> None:
        self.db = Database()
        self.kb = VectorKnowledgeBase()
        self.detector = ZScoreAnomalyDetector(DetectorSettings())
        self.assistant = IncidentAssistant(self.kb)
        self.engine = RealTimeLogEngine(self.db, self.kb, self.detector)


container = AppContainer()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    container.db.ensure_schema()
    # Load SentenceTransformer weights in a daemon thread so startup/shutdown stay non-blocking
    threading.Thread(target=container.kb.load_model, daemon=True).start()
    container.engine.start()
    try:
        yield
    finally:
        await container.engine.stop()


app = FastAPI(
    title="Automated Server Log Anomaly Detection & AI Assistant",
    version="1.0.0",
    lifespan=lifespan,
)

# Restrict browser access to the deployed frontend and local development origins.
# Add any verified custom frontend domain through CORS_ALLOWED_ORIGINS (comma-separated).
_default_origins = (
    ["https://logpulse-ai-one.vercel.app"]
    if IS_VERCEL
    else [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://logpulse-ai-one.vercel.app",
    ]
)
_allowed_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", ",".join(_default_origins)).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    db_status = container.db.status(check_connection=True)
    is_connected = bool(db_status.get("connected", False))
    schema_ready = bool(db_status.get("schema_initialized", False))
    is_persistent = bool(db_status.get("persistent", False))
    vercel_valid = (not IS_VERCEL) or db_status.get("backend") == "turso_libsql"

    overall = (
        "ok"
        if (is_connected and schema_ready and is_persistent and vercel_valid)
        else "degraded"
    )
    return {
        "status": overall,
        "database": db_status,
        "knowledge_base": container.kb.status(),
        "simulator": container.engine.status(),
        "stats": container.db.get_stats() if (is_connected and schema_ready) else None,
    }


@app.get("/api/dashboard")
def get_dashboard() -> dict[str, Any]:
    return {
        "logs": list(container.engine.recent_logs)[-80:],
        "metrics": container.db.get_recent_metrics(limit=40),
        "incidents": container.db.list_incidents(limit=40),
        "stats": container.db.get_stats(),
        "settings": container.detector.settings.model_dump(),
        "simulator": container.engine.status(),
        "knowledge_base": container.kb.status(),
    }


@app.get("/api/incidents")
def list_incidents(status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    return container.db.list_incidents(status=status, limit=limit)


@app.get("/api/incidents/{incident_id}")
def get_incident(incident_id: int) -> dict[str, Any]:
    incident = container.db.get_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@app.patch("/api/incidents/{incident_id}")
def update_incident(incident_id: int, req: IncidentUpdateRequest) -> dict[str, Any]:
    updated = container.db.update_incident_status(
        incident_id=incident_id,
        status=req.status,
        resolution_notes=req.resolution_notes,
        feedback_helpful=req.feedback_helpful,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Incident not found")

    if req.save_as_runbook and req.resolution_notes:
        slug = _slugify(req.runbook_title or updated["service"])
        rb_id = f"rb-custom-{slug}-{incident_id}"
        steps = [s.strip() for s in req.resolution_notes.splitlines() if s.strip()] or [req.resolution_notes]
        container.kb.upsert_runbook(
            {
                "id": rb_id,
                "title": req.runbook_title or f"Resolved: {updated['service']} Anomaly",
                "category": "Learned From Incidents",
                "severity_hint": updated["severity"],
                "error_pattern": updated["normalized_template"],
                "root_cause": f"Learned resolution for {updated['service']} error spike.",
                "fix_steps": steps,
                "prevention": "Captured via human-in-the-loop incident resolution.",
            }
        )
    return updated


@app.get("/api/incidents/{incident_id}/chat")
def get_incident_chat(incident_id: int) -> list[dict[str, Any]]:
    incident = container.db.get_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return container.db.get_chat_messages(incident_id)


@app.post("/api/incidents/{incident_id}/chat")
def chat_with_assistant(incident_id: int, req: ChatRequest) -> dict[str, Any]:
    incident = container.db.get_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    user_msg = container.db.add_chat_message(incident_id, "user", req.question)
    result = container.assistant.answer(incident, req.question)
    assistant_msg = container.db.add_chat_message(incident_id, "assistant", result["reply"])
    return {
        "user_message": user_msg,
        "assistant_message": assistant_msg,
        "matches": result["matches"],
        "mode": result["mode"],
    }


@app.post("/api/logs/ingest")
async def ingest_logs(req: IngestRequest) -> dict[str, Any]:
    results = []
    for raw_line in req.lines:
        res = await container.engine.process_raw_line(raw_line)
        if res:
            results.append(res)
    return {"processed": len(results), "results": results}


@app.post("/api/simulator/config")
def configure_simulator(req: SimulatorConfigRequest) -> dict[str, Any]:
    if req.simulator_running is not None:
        container.engine.simulator_running = req.simulator_running
    if req.scenario is not None:
        if req.scenario not in container.engine.status()["available_scenarios"]:
            raise HTTPException(status_code=400, detail=f"Unknown scenario: {req.scenario}")
        container.engine.scenario = req.scenario
    if req.rate_per_sec is not None:
        container.engine.rate_per_sec = req.rate_per_sec
    return container.engine.status()


@app.post("/api/simulator/burst")
async def trigger_burst(req: BurstRequest) -> dict[str, Any]:
    if req.scenario not in container.engine.status()["available_scenarios"]:
        raise HTTPException(status_code=400, detail=f"Unknown scenario: {req.scenario}")
    processed = await container.engine.trigger_burst(req.scenario, req.count)
    return {"triggered": req.scenario, "count": req.count, "processed": processed}


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return container.detector.settings.model_dump()


@app.put("/api/settings")
def update_settings(settings: DetectorSettings) -> dict[str, Any]:
    container.detector.update_settings(settings)
    return container.detector.settings.model_dump()


@app.get("/api/runbooks")
def list_runbooks() -> list[dict[str, Any]]:
    return container.kb.list_runbooks()


@app.post("/api/runbooks")
def create_runbook(req: RunbookCreateRequest) -> dict[str, Any]:
    """Normalize an error pattern and index a new runbook in ChromaDB."""
    slug = _slugify(req.title)
    rb_id = f"rb-custom-{slug}"
    normalized_pattern = normalize_message(req.error_pattern)
    return container.kb.upsert_runbook(
        {
            "id": rb_id,
            "title": req.title,
            "category": req.category,
            "severity_hint": req.severity_hint,
            "error_pattern": normalized_pattern,
            "root_cause": req.root_cause,
            "fix_steps": req.fix_steps,
            "prevention": req.prevention,
        }
    )


@app.post("/api/runbooks/search")
def search_runbooks(req: SemanticSearchRequest) -> dict[str, Any]:
    normalized = normalize_message(req.query)
    matches = container.kb.search_similar(normalized, top_k=req.top_k)
    return {
        "raw_query": req.query,
        "normalized_query": normalized,
        "matches": matches,
    }


@app.post("/api/demo/reset")
def reset_demo() -> dict[str, Any]:
    # Clearing persistent incident history must never be exposed on the public deployment.
    if IS_VERCEL:
        raise HTTPException(
            status_code=404,
            detail="Demo reset is disabled on the public deployment.",
        )
    container.db.clear_demo_data()
    container.engine.recent_logs.clear()
    container.detector = ZScoreAnomalyDetector(container.detector.settings)
    container.engine.detector = container.detector
    return {"reset": True}


@app.websocket("/ws/stream")
async def ws_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    q = container.engine.subscribe()
    try:
        await websocket.send_json(
            {
                "type": "snapshot",
                "payload": get_dashboard(),
            }
        )
        while True:
            event = await q.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        pass
    finally:
        container.engine.unsubscribe(q)


FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
