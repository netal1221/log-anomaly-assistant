from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import SQLITE_DB_PATH


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class Database:
    """Thread-safe SQLite storage for incidents, metrics, and assistant chat history."""

    def __init__(self, db_path: Path = SQLITE_DB_PATH) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self.init_schema()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    def init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(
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
                );

                CREATE INDEX IF NOT EXISTS idx_incidents_hash_status
                    ON incidents(template_hash, status);

                CREATE TABLE IF NOT EXISTS metric_buckets (
                    bucket_ts TEXT PRIMARY KEY,
                    total_logs INTEGER NOT NULL,
                    error_logs INTEGER NOT NULL,
                    warn_logs INTEGER NOT NULL,
                    z_score REAL NOT NULL,
                    baseline_mean REAL NOT NULL,
                    is_anomaly INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS incident_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE
                );
                """
            )

    def _row_to_incident(self, row: sqlite3.Row) -> dict[str, Any]:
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
        with self._conn() as conn:
            existing = conn.execute(
                """
                SELECT * FROM incidents
                WHERE template_hash = ? AND status != 'RESOLVED'
                ORDER BY id DESC LIMIT 1
                """,
                (template_hash,),
            ).fetchone()

            if existing:
                updated_dt = datetime.fromisoformat(existing["updated_at"].replace("Z", "+00:00"))
                now_dt = datetime.fromisoformat(now.replace("Z", "+00:00"))
                if (now_dt - updated_dt).total_seconds() <= cooldown_seconds:
                    new_z = max(float(existing["z_score"]), z_score)
                    new_err = max(int(existing["error_count"]), error_count)
                    new_occ = int(existing["occurrence_count"]) + 1
                    conn.execute(
                        """
                        UPDATE incidents
                        SET updated_at = ?, z_score = ?, error_count = ?,
                            occurrence_count = ?, raw_sample = ?
                        WHERE id = ?
                        """,
                        (now, new_z, new_err, new_occ, raw_sample, existing["id"]),
                    )
                    refreshed = conn.execute(
                        "SELECT * FROM incidents WHERE id = ?",
                        (existing["id"],),
                    ).fetchone()
                    return self._row_to_incident(refreshed), False

            cursor = conn.execute(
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
            )
            created = conn.execute(
                "SELECT * FROM incidents WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            return self._row_to_incident(created), True

    def list_incidents(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if status and status != "ALL":
                rows = conn.execute(
                    "SELECT * FROM incidents WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM incidents ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [self._row_to_incident(r) for r in rows]

    def get_incident(self, incident_id: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM incidents WHERE id = ?",
                (incident_id,),
            ).fetchone()
            return self._row_to_incident(row) if row else None

    def update_incident_status(
        self,
        incident_id: int,
        status: str,
        resolution_notes: str | None = None,
        feedback_helpful: int | None = None,
    ) -> dict[str, Any] | None:
        now = _utc_now()
        with self._conn() as conn:
            existing = conn.execute(
                "SELECT * FROM incidents WHERE id = ?",
                (incident_id,),
            ).fetchone()
            if not existing:
                return None

            notes = resolution_notes if resolution_notes is not None else existing["resolution_notes"]
            helpful = feedback_helpful if feedback_helpful is not None else existing["feedback_helpful"]
            conn.execute(
                """
                UPDATE incidents
                SET status = ?, resolution_notes = ?, feedback_helpful = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, notes, helpful, now, incident_id),
            )
            updated = conn.execute(
                "SELECT * FROM incidents WHERE id = ?",
                (incident_id,),
            ).fetchone()
            return self._row_to_incident(updated)

    def save_metric_bucket(self, bucket: dict[str, Any]) -> None:
        with self._conn() as conn:
            conn.execute(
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
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM metric_buckets ORDER BY bucket_ts DESC LIMIT ?",
                (limit,),
            ).fetchall()
            result = [dict(r) for r in rows]
            result.reverse()
            return result

    def add_chat_message(self, incident_id: int, role: str, content: str) -> dict[str, Any]:
        now = _utc_now()
        with self._conn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO incident_messages (incident_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (incident_id, role, content, now),
            )
            row = conn.execute(
                "SELECT * FROM incident_messages WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            return dict(row)

    def get_chat_messages(self, incident_id: int) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM incident_messages WHERE incident_id = ? ORDER BY id ASC",
                (incident_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_stats(self) -> dict[str, Any]:
        with self._conn() as conn:
            counts = conn.execute(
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
            ).fetchone()
            return dict(counts)

    def clear_demo_data(self) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM incident_messages")
            conn.execute("DELETE FROM incidents")
            conn.execute("DELETE FROM metric_buckets")
