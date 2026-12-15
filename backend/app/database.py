"""Persistence layer supporting local SQLite and Turso libSQL over HTTP."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Protocol

import httpx

from .config import IS_VERCEL, SQLITE_DB_PATH, get_turso_config

logger = logging.getLogger("logpulse.database")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


REQUIRED_TABLES = ("incidents", "metric_buckets", "incident_messages")

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS incidents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        service TEXT NOT NULL,
        severity TEXT NOT NULL,
        level TEXT NOT NULL,
        raw_sample TEXT NOT NULL,
        normalized_template TEXT NOT NULL,
        template_hash TEXT NOT NULL,
        z_score REAL NOT NULL,
        error_count INTEGER NOT NULL,
        baseline_mean REAL NOT NULL,
        occurrence_count INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL DEFAULT 'OPEN',
        top_runbook_id TEXT,
        top_similarity REAL DEFAULT 0.0,
        suggested_fixes TEXT NOT NULL DEFAULT '[]',
        entities TEXT NOT NULL DEFAULT '{}',
        resolution_notes TEXT DEFAULT '',
        feedback_helpful INTEGER
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_incidents_hash_status
        ON incidents(template_hash, status)
    """,
    """
    CREATE TABLE IF NOT EXISTS metric_buckets (
        bucket_ts TEXT PRIMARY KEY,
        total_logs INTEGER NOT NULL,
        error_logs INTEGER NOT NULL,
        warn_logs INTEGER NOT NULL,
        z_score REAL NOT NULL,
        baseline_mean REAL NOT NULL,
        is_anomaly INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS incident_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        incident_id INTEGER NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE
    )
    """,
]


class _DBAdapter(Protocol):
    def execute_many(self, statements: list[str]) -> None: ...
    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int | None: ...
    def execute_and_fetch_one(
        self, insert_sql: str, params: tuple[Any, ...], select_by_id_sql: str
    ) -> dict[str, Any]: ...
    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None: ...
    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]: ...
    def status(self, *, check_connection: bool = False) -> dict[str, Any]: ...


class _LocalSQLiteAdapter:
    """Thread-safe local SQLite adapter for development and single-node deployments."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    def execute_many(self, statements: list[str]) -> None:
        with self._conn() as conn:
            for stmt in statements:
                conn.execute(stmt)

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int | None:
        with self._conn() as conn:
            cursor = conn.execute(sql, params)
            return cursor.lastrowid

    def execute_and_fetch_one(
        self, insert_sql: str, params: tuple[Any, ...], select_by_id_sql: str
    ) -> dict[str, Any]:
        with self._conn() as conn:
            cursor = conn.execute(insert_sql, params)
            row = conn.execute(select_by_id_sql, (cursor.lastrowid,)).fetchone()
            if row is None:
                raise RuntimeError("SQLite insert did not return inserted row.")
            return dict(row)

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def status(self, *, check_connection: bool = False) -> dict[str, Any]:
        info: dict[str, Any] = {
            "backend": "sqlite_local",
            "persistent": not IS_VERCEL,
            "turso_configured": False,
            "path": str(self.db_path),
        }
        if IS_VERCEL:
            info["warning"] = (
                "TURSO_DATABASE_URL is not set on Vercel; writes go to ephemeral /tmp SQLite."
            )
        if check_connection:
            try:
                rows = self.fetch_all(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                )
                tables = [r["name"] for r in rows]
                info["connected"] = True
                info["tables"] = tables
                info["schema_initialized"] = all(t in tables for t in REQUIRED_TABLES)
                info["error"] = None
            except Exception as exc:
                logger.exception("Local SQLite health check failed")
                info["connected"] = False
                info["schema_initialized"] = False
                info["error"] = str(exc)
        return info


def _encode_turso_arg(value: Any) -> dict[str, Any]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "text", "value": str(value)}


def _decode_turso_cell(cell: dict[str, Any]) -> Any:
    cell_type = cell.get("type")
    value = cell.get("value")
    if cell_type == "null" or value is None:
        return None
    if cell_type == "integer":
        return int(value)
    if cell_type == "float":
        return float(value)
    return value


def normalize_turso_url(database_url: str) -> str:
    """Convert libsql:// URLs into clean HTTPS base URLs for the Turso /v2/pipeline API."""
    url = database_url.strip().strip("'\"").rstrip("/")
    if url.endswith("/v2/pipeline"):
        url = url[: -len("/v2/pipeline")]
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://") :]
    return url


class _TursoHttpAdapter:
    """Stateless HTTPS adapter targeting Turso libSQL's /v2/pipeline endpoint."""

    def __init__(
        self,
        database_url: str,
        auth_token: str,
        client: httpx.Client | None = None,
    ) -> None:
        clean_token = auth_token.strip().strip("'\"")
        if not clean_token:
            raise ValueError("TURSO_AUTH_TOKEN must be set when TURSO_DATABASE_URL is configured.")
        self.base_url = normalize_turso_url(database_url)
        if not self.base_url.startswith("https://") and not self.base_url.startswith("http://"):
            raise ValueError(
                f"Invalid TURSO_DATABASE_URL '{self.base_url}': expected libsql:// or https:// URL."
            )
        self.endpoint = f"{self.base_url}/v2/pipeline"
        self._headers = {
            "Authorization": f"Bearer {clean_token}",
            "Content-Type": "application/json",
        }
        self._lock = threading.RLock()
        self._owns_client = client is None
        self._client = client or self._build_client()

    def _build_client(self) -> httpx.Client:
        return httpx.Client(
            timeout=15.0,
            limits=httpx.Limits(max_keepalive_connections=5, keepalive_expiry=10.0),
        )

    def _post_pipeline(self, payload: dict[str, Any]) -> httpx.Response:
        with self._lock:
            try:
                return self._client.post(self.endpoint, json=payload, headers=self._headers)
            except httpx.TransportError as exc:
                if not self._owns_client:
                    logger.exception("Turso HTTP transport failure on %s: %s", self.endpoint, exc)
                    raise RuntimeError(f"Turso transport error: {exc}") from exc
                # Serverless instances may hold stale pooled sockets across freeze/thaw cycles.
                logger.warning("Retrying Turso request with fresh HTTP client after %s", exc)
                self._client.close()
                self._client = self._build_client()
                try:
                    return self._client.post(self.endpoint, json=payload, headers=self._headers)
                except httpx.HTTPError as retry_exc:
                    logger.exception("Turso HTTP request failed after retry: %s", retry_exc)
                    raise RuntimeError(f"Turso HTTP request failed: {retry_exc}") from retry_exc
            except httpx.HTTPError as exc:
                logger.exception("Turso HTTP request failed on %s: %s", self.endpoint, exc)
                raise RuntimeError(f"Turso HTTP request failed: {exc}") from exc

    def _run_pipeline(self, statements: list[tuple[str, tuple[Any, ...]]]) -> list[dict[str, Any]]:
        requests_payload: list[dict[str, Any]] = []
        for sql, params in statements:
            stmt: dict[str, Any] = {"sql": sql}
            if params:
                stmt["args"] = [_encode_turso_arg(p) for p in params]
            requests_payload.append({"type": "execute", "stmt": stmt})
        requests_payload.append({"type": "close"})

        resp = self._post_pipeline({"requests": requests_payload})
        if resp.status_code != 200:
            logger.error("Turso pipeline HTTP %s from %s: %s", resp.status_code, self.endpoint, resp.text)
            raise RuntimeError(f"Turso HTTP {resp.status_code}: {resp.text}")

        data = resp.json()
        results = data.get("results") or []
        if len(results) < len(statements):
            logger.error("Turso returned %s results for %s statements", len(results), len(statements))
            raise RuntimeError("Incomplete Turso pipeline response.")

        exec_results: list[dict[str, Any]] = []
        for item in results[: len(statements)]:
            if item.get("type") == "error":
                msg = (item.get("error") or {}).get("message", "Unknown Turso SQL error")
                logger.error("Turso SQL error: %s", msg)
                raise RuntimeError(f"Turso SQL error: {msg}")
            exec_results.append((item.get("response") or {}).get("result") or {})
        return exec_results

    def _parse_rows(self, result: dict[str, Any]) -> list[dict[str, Any]]:
        cols = [col["name"] for col in (result.get("cols") or [])]
        raw_rows = result.get("rows") or []
        parsed: list[dict[str, Any]] = []
        for row in raw_rows:
            parsed.append({name: _decode_turso_cell(cell) for name, cell in zip(cols, row)})
        return parsed

    def execute_many(self, statements: list[str]) -> None:
        self._run_pipeline([(stmt, ()) for stmt in statements])

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int | None:
        result = self._run_pipeline([(sql, params)])[0]
        last_id = result.get("last_insert_rowid")
        return int(last_id) if last_id is not None else None

    def execute_and_fetch_one(
        self, insert_sql: str, params: tuple[Any, ...], select_by_id_sql: str
    ) -> dict[str, Any]:
        # Run INSERT and SELECT last_insert_rowid() in one pipeline round-trip.
        select_sql = select_by_id_sql.replace("WHERE id = ?", "WHERE id = last_insert_rowid()")
        results = self._run_pipeline([(insert_sql, params), (select_sql, ())])
        rows = self._parse_rows(results[1])
        if not rows:
            logger.error("Turso insert succeeded but SELECT last_insert_rowid() returned 0 rows.")
            raise RuntimeError("Turso insert did not return inserted row.")
        return rows[0]

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        result = self._run_pipeline([(sql, params)])[0]
        return self._parse_rows(result)

    def status(self, *, check_connection: bool = False) -> dict[str, Any]:
        info: dict[str, Any] = {
            "backend": "turso_libsql",
            "persistent": True,
            "turso_configured": True,
            "url": self.base_url,
        }
        if check_connection:
            try:
                rows = self.fetch_all(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                )
                tables = [r["name"] for r in rows]
                info["connected"] = True
                info["tables"] = tables
                info["schema_initialized"] = all(t in tables for t in REQUIRED_TABLES)
                info["error"] = None
            except Exception as exc:
                logger.exception("Turso health check failed")
                info["connected"] = False
                info["schema_initialized"] = False
                info["error"] = str(exc)
        return info


class Database:
    """Unified persistence facade for incidents, metric buckets, and assistant chat history."""

    def __init__(
        self,
        db_path: Path = SQLITE_DB_PATH,
        *,
        turso_url: str | None = None,
        turso_token: str | None = None,
        turso_client: httpx.Client | None = None,
    ) -> None:
        env_url, env_token = get_turso_config()
        resolved_url = env_url if turso_url is None else turso_url.strip().strip("'\"")
        resolved_token = env_token if turso_token is None else turso_token.strip().strip("'\"")

        if resolved_url:
            self._adapter: _DBAdapter = _TursoHttpAdapter(
                database_url=resolved_url,
                auth_token=resolved_token,
                client=turso_client,
            )
            logger.info("Initialized Turso libSQL adapter (%s)", self._adapter.status()["url"])
        else:
            if IS_VERCEL:
                logger.error(
                    "VERCEL runtime detected without TURSO_DATABASE_URL; "
                    "falling back to ephemeral /tmp SQLite (%s).",
                    db_path,
                )
            else:
                logger.info("Initialized local SQLite adapter (%s)", db_path)
            self._adapter = _LocalSQLiteAdapter(db_path=db_path)

        self.db_path = db_path
        self._schema_ready = False
        self.init_schema()

    def status(self, *, check_connection: bool = False) -> dict[str, Any]:
        """Return active storage backend metadata and optional live connectivity check."""
        info = self._adapter.status(check_connection=check_connection)
        info.setdefault("schema_initialized", self._schema_ready)
        return info

    def init_schema(self) -> None:
        """Create required tables and indexes if they do not exist."""
        try:
            self._adapter.execute_many(SCHEMA_STATEMENTS)
            self._schema_ready = True
        except Exception:
            self._schema_ready = False
            logger.exception("Database schema initialization failed on backend=%s", self._adapter.status()["backend"])
            raise

    def ensure_schema(self) -> None:
        """Verify schema exists during startup lifespan."""
        self.init_schema()

    def _row_to_incident(self, row: dict[str, Any]) -> dict[str, Any]:
        item = dict(row)
        item["suggested_fixes"] = json.loads(item["suggested_fixes"] or "[]")
        item["entities"] = json.loads(item["entities"] or "{}")
        return item

    def upsert_incident(
        self,
        *,
        service: str,
        severity: str,
        level: str,
        raw_sample: str,
        normalized_template: str,
        template_hash: str,
        z_score: float,
        error_count: int,
        baseline_mean: float,
        top_runbook_id: str | None,
        top_similarity: float,
        suggested_fixes: list[dict[str, Any]],
        entities: dict[str, Any],
        cooldown_seconds: int = 20,
    ) -> tuple[dict[str, Any], bool]:
        """Group active spikes with the same template within cooldown, or insert a new incident."""
        now = _utc_now()
        existing = self._adapter.fetch_one(
            """
            SELECT * FROM incidents
            WHERE template_hash = ? AND status != 'RESOLVED'
            ORDER BY id DESC LIMIT 1
            """,
            (template_hash,),
        )

        if existing:
            updated_dt = datetime.fromisoformat(existing["updated_at"].replace("Z", "+00:00"))
            now_dt = datetime.fromisoformat(now.replace("Z", "+00:00"))
            if (now_dt - updated_dt).total_seconds() <= cooldown_seconds:
                new_z = max(float(existing["z_score"]), z_score)
                new_err = max(int(existing["error_count"]), error_count)
                new_occ = int(existing["occurrence_count"]) + 1
                self._adapter.execute(
                    """
                    UPDATE incidents
                    SET updated_at = ?, z_score = ?, error_count = ?,
                        occurrence_count = ?, raw_sample = ?
                    WHERE id = ?
                    """,
                    (now, new_z, new_err, new_occ, raw_sample, existing["id"]),
                )
                refreshed = self._adapter.fetch_one(
                    "SELECT * FROM incidents WHERE id = ?",
                    (existing["id"],),
                )
                return self._row_to_incident(refreshed or existing), False

        created = self._adapter.execute_and_fetch_one(
            """
            INSERT INTO incidents (
                created_at, updated_at, service, severity, level,
                raw_sample, normalized_template, template_hash,
                z_score, error_count, baseline_mean, occurrence_count,
                status, top_runbook_id, top_similarity, suggested_fixes, entities
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'OPEN', ?, ?, ?, ?)
            """,
            (
                now,
                now,
                service,
                severity,
                level,
                raw_sample,
                normalized_template,
                template_hash,
                z_score,
                error_count,
                baseline_mean,
                top_runbook_id,
                top_similarity,
                json.dumps(suggested_fixes),
                json.dumps(entities),
            ),
            "SELECT * FROM incidents WHERE id = ?",
        )
        return self._row_to_incident(created), True

    def list_incidents(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """List recent incidents ordered newest first, optionally filtered by status."""
        if status and status != "ALL":
            rows = self._adapter.fetch_all(
                "SELECT * FROM incidents WHERE status = ? ORDER BY id DESC LIMIT ?",
                (status, limit),
            )
        else:
            rows = self._adapter.fetch_all(
                "SELECT * FROM incidents ORDER BY id DESC LIMIT ?",
                (limit,),
            )
        return [self._row_to_incident(r) for r in rows]

    def get_incident(self, incident_id: int) -> dict[str, Any] | None:
        """Fetch a single incident record by ID."""
        row = self._adapter.fetch_one(
            "SELECT * FROM incidents WHERE id = ?",
            (incident_id,),
        )
        return self._row_to_incident(row) if row else None

    def update_incident_status(
        self,
        incident_id: int,
        status: str,
        resolution_notes: str | None = None,
        feedback_helpful: int | None = None,
    ) -> dict[str, Any] | None:
        """Update incident workflow status, resolution notes, and helpfulness feedback."""
        now = _utc_now()
        existing = self._adapter.fetch_one(
            "SELECT * FROM incidents WHERE id = ?",
            (incident_id,),
        )
        if not existing:
            return None

        notes = resolution_notes if resolution_notes is not None else existing["resolution_notes"]
        helpful = feedback_helpful if feedback_helpful is not None else existing["feedback_helpful"]
        self._adapter.execute(
            """
            UPDATE incidents
            SET status = ?, resolution_notes = ?, feedback_helpful = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, notes, helpful, now, incident_id),
        )
        updated = self._adapter.fetch_one(
            "SELECT * FROM incidents WHERE id = ?",
            (incident_id,),
        )
        return self._row_to_incident(updated) if updated else None

    def save_metric_bucket(self, bucket: dict[str, Any]) -> None:
        """Persist or update a 5-second metric bucket snapshot."""
        self._adapter.execute(
            """
            INSERT OR REPLACE INTO metric_buckets (
                bucket_ts, total_logs, error_logs, warn_logs,
                z_score, baseline_mean, is_anomaly
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bucket["bucket_ts"],
                bucket["total_logs"],
                bucket["error_logs"],
                bucket["warn_logs"],
                bucket["z_score"],
                bucket["baseline_mean"],
                1 if bucket["is_anomaly"] else 0,
            ),
        )

    def get_recent_metrics(self, limit: int = 40) -> list[dict[str, Any]]:
        """Return recent metric buckets in chronological order."""
        rows = self._adapter.fetch_all(
            "SELECT * FROM metric_buckets ORDER BY bucket_ts DESC LIMIT ?",
            (limit,),
        )
        rows.reverse()
        return rows

    def add_chat_message(self, incident_id: int, role: str, content: str) -> dict[str, Any]:
        """Append a user or assistant message to an incident's chat transcript."""
        now = _utc_now()
        return self._adapter.execute_and_fetch_one(
            """
            INSERT INTO incident_messages (incident_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (incident_id, role, content, now),
            "SELECT * FROM incident_messages WHERE id = ?",
        )

    def get_chat_messages(self, incident_id: int) -> list[dict[str, Any]]:
        """Retrieve ordered chat messages for a given incident."""
        return self._adapter.fetch_all(
            "SELECT * FROM incident_messages WHERE incident_id = ? ORDER BY id ASC",
            (incident_id,),
        )

    def get_stats(self) -> dict[str, Any]:
        """Compute aggregate incident counts, peak Z-Score, and mean similarity."""
        counts = self._adapter.fetch_one(
            """
            SELECT
                COUNT(*) AS total_incidents,
                COALESCE(SUM(CASE WHEN status = 'OPEN' THEN 1 ELSE 0 END), 0) AS open_incidents,
                COALESCE(SUM(CASE WHEN status = 'INVESTIGATING' THEN 1 ELSE 0 END), 0) AS investigating_incidents,
                COALESCE(SUM(CASE WHEN status = 'RESOLVED' THEN 1 ELSE 0 END), 0) AS resolved_incidents,
                COALESCE(MAX(z_score), 0.0) AS peak_z_score,
                COALESCE(AVG(top_similarity), 0.0) AS avg_similarity
            FROM incidents
            """
        )
        return counts or {
            "total_incidents": 0,
            "open_incidents": 0,
            "investigating_incidents": 0,
            "resolved_incidents": 0,
            "peak_z_score": 0.0,
            "avg_similarity": 0.0,
        }

    def clear_demo_data(self) -> None:
        """Delete stored incidents, chat messages, and metric buckets for a clean reset."""
        self._adapter.execute_many(
            [
                "DELETE FROM incident_messages",
                "DELETE FROM incidents",
                "DELETE FROM metric_buckets",
            ]
        )
