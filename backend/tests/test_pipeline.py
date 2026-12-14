from pathlib import Path
import tempfile
import time

from fastapi.testclient import TestClient

from app.anomaly_detector import ZScoreAnomalyDetector
from app.config import DetectorSettings
from app.database import Database
from app.log_parser import parse_log_line
from app.main import app, container


def test_regex_log_parser_and_normalization():
    raw = (
        "2026-12-14T15:35:01.123Z [ERROR] [db-service] "
        "ConnectionPoolTimeout: Timed out waiting 5200ms for connection from 10.0.4.22:5432 "
        "req_id=9f8a7b6c-1234-4321-abcd-1234567890ab"
    )
    parsed = parse_log_line(raw)
    assert parsed is not None
    assert parsed.level == "ERROR"
    assert parsed.service == "db-service"
    assert "<IP>" in parsed.normalized_template
    assert "<NUM>" in parsed.normalized_template
    assert "10.0.4.22:5432" in parsed.entities["ips"]


def test_zscore_detector_triggers_on_spike():
    settings = DetectorSettings(
        bucket_seconds=5,
        window_size=6,
        z_threshold=2.0,
        min_errors_for_alert=3,
        cooldown_seconds=10,
    )
    detector = ZScoreAnomalyDetector(settings)

    base_ts = 1_700_000_000.0
    for idx in range(6):
        t = base_ts + idx * 5
        detector.record_log("INFO", "h1", now_ts=t)
        if idx % 2 == 0:
            detector.record_log("ERROR", "h_err", now_ts=t + 0.1)

    spike_t = base_ts + 6 * 5
    res = None
    for i in range(5):
        res = detector.record_log("ERROR", "h_spike", now_ts=spike_t + i * 0.1)

    assert res is not None
    assert res["is_anomaly"] is True
    assert res["z_score"] >= 2.0


def test_sqlite_incident_deduplication_and_status():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        inc1, created1 = db.upsert_incident(
            service="db-service",
            severity="CRITICAL",
            level="ERROR",
            raw_sample="raw 1",
            normalized_template="ConnectionPoolTimeout <IP>",
            template_hash="abc123",
            z_score=3.4,
            error_count=5,
            baseline_mean=0.5,
            top_runbook_id="rb-db-pool-exhaustion",
            top_similarity=0.89,
            suggested_fixes=[{"id": "rb-db-pool-exhaustion", "cosine_similarity": 0.89}],
            entities={"ips": ["10.0.0.1"]},
            cooldown_seconds=30,
        )
        assert created1 is True

        inc2, created2 = db.upsert_incident(
            service="db-service",
            severity="CRITICAL",
            level="ERROR",
            raw_sample="raw 2",
            normalized_template="ConnectionPoolTimeout <IP>",
            template_hash="abc123",
            z_score=4.2,
            error_count=7,
            baseline_mean=0.5,
            top_runbook_id="rb-db-pool-exhaustion",
            top_similarity=0.89,
            suggested_fixes=[],
            entities={},
            cooldown_seconds=30,
        )
        assert created2 is False
        assert inc2["id"] == inc1["id"]
        assert inc2["occurrence_count"] == 2
        assert inc2["z_score"] == 4.2

        updated = db.update_incident_status(inc1["id"], "RESOLVED", "Increased pool size", 1)
        assert updated is not None
        assert updated["status"] == "RESOLVED"
        assert updated["feedback_helpful"] == 1


def test_api_end_to_end_pipeline_and_assistant():
    with TestClient(app) as client:
        # Wait briefly for background SentenceTransformer model warmup
        deadline = time.time() + 15
        while container.kb.status()["model_status"] == "initializing" and time.time() < deadline:
            time.sleep(0.2)

        client.post("/api/demo/reset")

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        search = client.post(
            "/api/runbooks/search",
            json={"query": "ConnectionPoolTimeout: Timed out waiting 5000ms for PostgreSQL 10.0.0.5:5432"},
        )
        assert search.status_code == 200
        data = search.json()
        assert len(data["matches"]) > 0
        assert data["matches"][0]["id"] == "rb-db-pool-exhaustion"
        assert data["matches"][0]["cosine_similarity"] > 0.3

        # Trigger enough errors in one bucket to fire a Z-Score incident
        ingest = client.post(
            "/api/logs/ingest",
            json={
                "lines": [
                    f"2026-12-14T15:40:0{i}Z [ERROR] [db-service] ConnectionPoolTimeout waiting 5000ms for 10.0.1.{i}:5432"
                    for i in range(1, 6)
                ]
            },
        )
        assert ingest.status_code == 200
        assert ingest.json()["processed"] == 5

        incidents = client.get("/api/incidents").json()
        assert len(incidents) >= 1
        inc_id = incidents[0]["id"]

        chat = client.post(
            f"/api/incidents/{inc_id}/chat",
            json={"question": "Why did this happen?"},
        )
        assert chat.status_code == 200
        assert "PostgreSQL" in chat.json()["assistant_message"]["content"]

        resolved = client.patch(
            f"/api/incidents/{inc_id}",
            json={"status": "RESOLVED", "resolution_notes": "Restarted pooler", "feedback_helpful": 1},
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "RESOLVED"
        client.post("/api/demo/reset")
