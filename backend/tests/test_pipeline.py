from pathlib import Path
import json
import sqlite3
import tempfile
import time

import httpx
from fastapi.testclient import TestClient

from app.anomaly_detector import ZScoreAnomalyDetector
from app.config import DetectorSettings
from app.database import Database, normalize_turso_url
from app.log_parser import normalize_message, parse_log_line
from app.main import app, container
from app.vector_store import VectorKnowledgeBase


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
        health_json = health.json()
        assert health_json["status"] == "ok"
        assert health_json["database"]["connected"] is True
        assert health_json["database"]["schema_initialized"] is True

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


def test_turso_http_adapter_pipeline_and_crud():
    assert normalize_turso_url("libsql://logpulse-demo.turso.io/") == "https://logpulse-demo.turso.io"

    backing = sqlite3.connect(":memory:")

    def _decode_arg(arg):
        t = arg["type"]
        if t == "null":
            return None
        if t == "integer":
            return int(arg["value"])
        if t == "float":
            return float(arg["value"])
        return arg["value"]

    def _encode_cell(val):
        if val is None:
            return {"type": "null", "value": None}
        if isinstance(val, int):
            return {"type": "integer", "value": str(val)}
        if isinstance(val, float):
            return {"type": "float", "value": val}
        return {"type": "text", "value": str(val)}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/pipeline"
        assert request.headers.get("Authorization") == "Bearer test-token"
        body = json.loads(request.content.decode("utf-8"))
        results = []
        for item in body["requests"]:
            if item["type"] == "close":
                results.append({"type": "ok", "response": {"type": "close"}})
                continue
            stmt = item["stmt"]
            params = tuple(_decode_arg(a) for a in stmt.get("args", []))
            cur = backing.execute(stmt["sql"], params)
            backing.commit()
            cols = [{"name": d[0]} for d in (cur.description or [])]
            rows = [[_encode_cell(v) for v in r] for r in cur.fetchall()]
            results.append(
                {
                    "type": "ok",
                    "response": {
                        "type": "execute",
                        "result": {
                            "cols": cols,
                            "rows": rows,
                            "last_insert_rowid": str(cur.lastrowid) if cur.lastrowid is not None else None,
                        },
                    },
                }
            )
        return httpx.Response(200, json={"results": results})

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    db = Database(
        turso_url="libsql://logpulse-demo.turso.io",
        turso_token="test-token",
        turso_client=mock_client,
    )
    assert db.status()["backend"] == "turso_libsql"
    assert db.status()["persistent"] is True

    inc, created = db.upsert_incident(
        service="api-gateway",
        severity="HIGH",
        level="ERROR",
        raw_sample="HTTP 502 upstream closed",
        normalized_template="HTTP <NUM> upstream closed",
        template_hash="turso123",
        z_score=3.1,
        error_count=4,
        baseline_mean=0.5,
        top_runbook_id="rb-nginx-502",
        top_similarity=0.82,
        suggested_fixes=[{"id": "rb-nginx-502", "cosine_similarity": 0.82}],
        entities={"ips": ["10.0.0.8"]},
        cooldown_seconds=30,
    )
    assert created is True
    assert inc["id"] == 1
    assert db.list_incidents()[0]["service"] == "api-gateway"

    db.save_metric_bucket(
        {
            "bucket_ts": "2026-12-15T12:00:00Z",
            "total_logs": 10,
            "error_logs": 4,
            "warn_logs": 1,
            "z_score": 3.1,
            "baseline_mean": 0.5,
            "is_anomaly": True,
        }
    )
    assert len(db.get_recent_metrics()) == 1

    msg = db.add_chat_message(inc["id"], "user", "Why 502?")
    assert msg["content"] == "Why 502?"
    assert len(db.get_chat_messages(inc["id"])) == 1

    updated = db.update_incident_status(inc["id"], "RESOLVED", "Restarted worker", 1)
    assert updated is not None and updated["status"] == "RESOLVED"
    assert db.get_stats()["resolved_incidents"] == 1

    db.clear_demo_data()
    assert db.get_stats()["total_incidents"] == 0
    backing.close()


def test_tfidf_lightweight_cosine_retrieval():
    with tempfile.TemporaryDirectory() as tmp:
        kb = VectorKnowledgeBase(
            store_path=Path(tmp) / "runbooks.json",
            enable_heavy_ml=False,
        )
        assert kb.status()["embedding_model"] == "tfidf-cosine-v1"
        assert kb.status()["model_status"] == "ready"
        assert kb.status()["runbook_count"] == 12

        cases = [
            (
                "ConnectionPoolTimeout: Timed out waiting 5000ms for connection SQLSTATE 53300",
                "rb-db-pool-exhaustion",
            ),
            (
                "OutOfMemoryError: JavaScript heap out of memory killed process exit code 137",
                "rb-oom-killed",
            ),
            (
                "connect() failed while connecting to upstream HTTP 502 Bad Gateway",
                "rb-nginx-502",
            ),
            (
                "IOError: ENOSPC: no space left on device write failed disk usage 100%",
                "rb-disk-full",
            ),
        ]
        for query, expected_id in cases:
            matches = kb.search_similar(normalize_message(query), top_k=3)
            assert len(matches) == 3
            assert matches[0]["id"] == expected_id
            assert 0.0 < matches[0]["cosine_similarity"] <= 1.0

        kb.upsert_runbook(
            {
                "id": "rb-custom-rabbitmq",
                "title": "RabbitMQ Channel Exhaustion",
                "category": "Messaging",
                "severity_hint": "HIGH",
                "error_pattern": "AMQPChannelError maximum channel count reached",
                "root_cause": "Channels opened per request without closing.",
                "fix_steps": ["Reuse pooled AMQP channels."],
                "prevention": "Monitor open channel metrics.",
            }
        )
        custom_matches = kb.search_similar("AMQPChannelError maximum channel count reached", top_k=1)
        assert custom_matches[0]["id"] == "rb-custom-rabbitmq"
        assert custom_matches[0]["cosine_similarity"] > 0.3


def test_turso_error_logging_and_health_check(caplog):
    import logging
    import pytest

    assert (
        normalize_turso_url(' "libsql://logpulse-demo.turso.io/v2/pipeline" ')
        == "https://logpulse-demo.turso.io"
    )

    with pytest.raises(ValueError, match="TURSO_AUTH_TOKEN"):
        Database(turso_url="libsql://logpulse-demo.turso.io", turso_token="")

    fail_flag = {"fail": False}
    backing = sqlite3.connect(":memory:")

    def handler(request: httpx.Request) -> httpx.Response:
        if fail_flag["fail"]:
            return httpx.Response(401, text="Unauthorized token")
        body = json.loads(request.content.decode("utf-8"))
        results = []
        for item in body["requests"]:
            if item["type"] == "close":
                results.append({"type": "ok", "response": {"type": "close"}})
                continue
            stmt = item["stmt"]
            cur = backing.execute(stmt["sql"])
            backing.commit()
            cols = [{"name": d[0]} for d in (cur.description or [])]
            rows = [[{"type": "text", "value": str(v)} for v in r] for r in cur.fetchall()]
            results.append(
                {
                    "type": "ok",
                    "response": {
                        "type": "execute",
                        "result": {"cols": cols, "rows": rows},
                    },
                }
            )
        return httpx.Response(200, json={"results": results})

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    db = Database(
        turso_url="libsql://logpulse-demo.turso.io",
        turso_token="test-token",
        turso_client=mock_client,
    )

    ok_status = db.status(check_connection=True)
    assert ok_status["connected"] is True
    assert ok_status["turso_configured"] is True
    assert ok_status["schema_initialized"] is True
    assert set(ok_status["tables"]) >= {"incidents", "metric_buckets", "incident_messages"}

    fail_flag["fail"] = True
    with caplog.at_level(logging.ERROR, logger="logpulse.database"):
        with pytest.raises(RuntimeError, match="Turso HTTP 401"):
            db.save_metric_bucket(
                {
                    "bucket_ts": "2026-12-15T15:00:00Z",
                    "total_logs": 1,
                    "error_logs": 1,
                    "warn_logs": 0,
                    "z_score": 0.5,
                    "baseline_mean": 0.5,
                    "is_anomaly": False,
                }
            )
    assert any("Turso pipeline HTTP 401" in rec.message for rec in caplog.records)

    bad_status = db.status(check_connection=True)
    assert bad_status["connected"] is False
    assert "401" in (bad_status["error"] or "")
    backing.close()


def test_health_status_vercel_and_persistence_rules(monkeypatch):
    import app.main as main_mod

    with TestClient(app) as client:
        # 1. Local SQLite healthy -> "ok"
        monkeypatch.setattr(main_mod, "IS_VERCEL", False)
        local_ok = client.get("/api/health")
        assert local_ok.status_code == 200
        assert local_ok.json()["status"] == "ok"
        assert local_ok.json()["database"]["backend"] == "sqlite_local"

        # 2. Vercel using temporary SQLite -> "degraded" even when connected
        monkeypatch.setattr(main_mod, "IS_VERCEL", True)
        monkeypatch.setattr(
            container.db,
            "status",
            lambda check_connection=False: {
                "backend": "sqlite_local",
                "persistent": False,
                "turso_configured": False,
                "connected": True,
                "schema_initialized": True,
            },
        )
        vercel_sqlite = client.get("/api/health")
        assert vercel_sqlite.status_code == 200
        assert vercel_sqlite.json()["status"] == "degraded"

        # 3. Vercel with Turso connected, schema ready, persistent -> "ok"
        monkeypatch.setattr(
            container.db,
            "status",
            lambda check_connection=False: {
                "backend": "turso_libsql",
                "persistent": True,
                "turso_configured": True,
                "connected": True,
                "schema_initialized": True,
            },
        )
        vercel_turso = client.get("/api/health")
        assert vercel_turso.status_code == 200
        assert vercel_turso.json()["status"] == "ok"

        # 4. Schema not initialized or disconnected -> "degraded"
        monkeypatch.setattr(
            container.db,
            "status",
            lambda check_connection=False: {
                "backend": "turso_libsql",
                "persistent": True,
                "turso_configured": True,
                "connected": True,
                "schema_initialized": False,
            },
        )
        no_schema = client.get("/api/health")
        assert no_schema.status_code == 200
        assert no_schema.json()["status"] == "degraded"
        assert no_schema.json()["stats"] is None

        monkeypatch.setattr(
            container.db,
            "status",
            lambda check_connection=False: {
                "backend": "turso_libsql",
                "persistent": True,
                "turso_configured": True,
                "connected": False,
                "schema_initialized": False,
                "error": "HTTP 401",
            },
        )
        disconnected = client.get("/api/health")
        assert disconnected.status_code == 200
        assert disconnected.json()["status"] == "degraded"
        assert disconnected.json()["stats"] is None
