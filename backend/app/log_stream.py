"""Real-time log file tailer, traffic/chaos simulator, and WebSocket event broadcaster."""

from __future__ import annotations

import asyncio
import random
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .anomaly_detector import ZScoreAnomalyDetector
from .config import IS_VERCEL, LOG_FILE_PATH, DetectorSettings
from .database import Database
from .log_parser import parse_log_line
from .vector_store import VectorKnowledgeBase


SCENARIO_DESCRIPTIONS = {
    "normal": "Healthy mixed traffic (INFO & occasional WARN)",
    "db_pool_spike": "PostgreSQL Connection Pool Exhaustion surge",
    "oom_crash": "Worker Memory Leak -> OOMKilled burst",
    "nginx_502": "Nginx 502 Bad Gateway upstream cascade",
    "auth_bruteforce": "Auth Brute-Force / JWT signature failure spike",
    "disk_full": "Storage ENOSPC no space left on device spike",
}


class RealTimeLogEngine:
    """Tails app.log, drives optional chaos scenarios, detects Z-Score spikes, and notifies WS clients."""

    def __init__(
        self,
        db: Database,
        kb: VectorKnowledgeBase,
        detector: ZScoreAnomalyDetector,
        log_path: Path = LOG_FILE_PATH,
    ) -> None:
        self.db = db
        self.kb = kb
        self.detector = detector
        self.log_path = log_path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.log_path.exists():
            self.log_path.write_text("", encoding="utf-8")

        self.recent_logs: deque[dict[str, Any]] = deque(maxlen=150)
        self.clients: set[asyncio.Queue[dict[str, Any]]] = set()

        self.simulator_running: bool = True
        self.scenario: str = "normal"
        self.rate_per_sec: float = 3.0
        self._tasks: list[asyncio.Task[Any]] = []
        self._stop_event = asyncio.Event()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        """Register a WebSocket client queue for live log, metric, and incident events."""
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self.clients.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        """Remove a disconnected WebSocket client queue."""
        self.clients.discard(q)

    async def broadcast(self, event_type: str, payload: Any) -> None:
        """Push an event to all active WebSocket queues, dropping stale full queues."""
        if not self.clients:
            return
        message = {"type": event_type, "payload": payload}
        dead: list[asyncio.Queue[dict[str, Any]]] = []
        for q in list(self.clients):
            try:
                if q.full():
                    q.get_nowait()
                q.put_nowait(message)
            except Exception:
                dead.append(q)
        for q in dead:
            self.clients.discard(q)

    def _build_simulated_line(self) -> str:
        ts = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        req_id = str(uuid.uuid4())
        ip = f"10.0.{random.randint(1, 24)}.{random.randint(10, 240)}"

        if self.scenario == "db_pool_spike" and random.random() < 0.78:
            wait_ms = random.randint(4800, 9500)
            active = random.randint(48, 50)
            return (
                f"{ts} [ERROR] [db-service] ConnectionPoolTimeout: Timed out waiting {wait_ms}ms "
                f"for connection from {ip}:5432 SQLSTATE 53300 remaining connection slots are reserved "
                f"active={active}/50 req_id={req_id}"
            )
        if self.scenario == "oom_crash" and random.random() < 0.78:
            rss = random.randint(1950, 2048)
            return (
                f"{ts} [CRITICAL] [worker-node] OutOfMemoryError: JavaScript heap out of memory "
                f"killed process exit code 137 RSS={rss}MB exceeded cgroup limit req_id={req_id}"
            )
        if self.scenario == "nginx_502" and random.random() < 0.78:
            return (
                f"{ts} [ERROR] [api-gateway] connect() failed (111: Connection refused) while "
                f"connecting to upstream {ip}:8000 upstream prematurely closed connection HTTP 502 Bad Gateway req_id={req_id}"
            )
        if self.scenario == "auth_bruteforce" and random.random() < 0.78:
            ext_ip = f"185.220.{random.randint(10, 99)}.{random.randint(2, 250)}"
            return (
                f"{ts} [ERROR] [auth-service] AuthError: Invalid credentials or JWT signature "
                f"verification failed from {ext_ip}:443 HTTP 401 Unauthorized excessive failed login attempts req_id={req_id}"
            )
        if self.scenario == "disk_full" and random.random() < 0.78:
            return (
                f"{ts} [CRITICAL] [storage-worker] IOError: ENOSPC: no space left on device "
                f"write failed at /var/log/app/events.wal disk usage 100% req_id={req_id}"
            )

        # Normal background traffic mix
        roll = random.random()
        if roll < 0.72:
            svc = random.choice(["api-gateway", "auth-service", "order-service", "db-service"])
            latency = random.randint(8, 95)
            return f"{ts} [INFO] [{svc}] Request completed HTTP 200 latency={latency}ms from {ip} req_id={req_id}"
        if roll < 0.92:
            svc = random.choice(["cache-service", "order-service", "api-gateway"])
            latency = random.randint(220, 650)
            return f"{ts} [WARN] [{svc}] Slow downstream response latency={latency}ms from {ip} req_id={req_id}"
        return (
            f"{ts} [ERROR] [cache-service] RedisConnectionException: Command timed out after 300ms "
            f"to {ip}:6379 req_id={req_id}"
        )

    async def process_raw_line(self, raw_line: str) -> dict[str, Any] | None:
        """Parse one log line, update Z-Score buckets, persist any anomaly, and broadcast."""
        parsed = parse_log_line(raw_line)
        if not parsed:
            return None

        parsed_dict = parsed.to_dict()
        self.recent_logs.append(parsed_dict)

        detection = self.detector.record_log(
            level=parsed.level,
            template_hash=parsed.template_hash,
        )

        if detection["completed_bucket"]:
            self.db.save_metric_bucket(detection["completed_bucket"])
        self.db.save_metric_bucket(detection["bucket"])

        incident_event: dict[str, Any] | None = None
        if detection["should_record_incident"]:
            matches = self.kb.search_similar(
                f"{parsed.service} {parsed.normalized_template}",
                top_k=3,
            )
            top = matches[0] if matches else None
            severity = "CRITICAL" if (parsed.level == "CRITICAL" or detection["z_score"] >= 4.0) else "HIGH"
            incident, created = self.db.upsert_incident(
                service=parsed.service,
                severity=severity,
                level=parsed.level,
                raw_sample=parsed.raw,
                normalized_template=parsed.normalized_template,
                template_hash=parsed.template_hash,
                z_score=detection["z_score"],
                error_count=detection["error_count"],
                baseline_mean=detection["baseline_mean"],
                top_runbook_id=top["id"] if top else None,
                top_similarity=top["cosine_similarity"] if top else 0.0,
                suggested_fixes=matches,
                entities=parsed.entities,
                cooldown_seconds=self.detector.settings.cooldown_seconds,
            )
            incident_event = {"incident": incident, "created": created}

        await self.broadcast("log", parsed_dict)
        await self.broadcast("metric", detection["bucket"])
        if incident_event:
            await self.broadcast("incident", incident_event)

        return {
            "log": parsed_dict,
            "metric": detection["bucket"],
            "incident_event": incident_event,
        }

    async def _tail_file_loop(self) -> None:
        # Seek to end on startup so we stream new incoming lines in real time
        with self.log_path.open("r", encoding="utf-8", errors="replace") as fh:
            fh.seek(0, 2)
            while not self._stop_event.is_set():
                line = fh.readline()
                if line:
                    await self.process_raw_line(line)
                else:
                    await asyncio.sleep(0.15)

    async def _simulator_loop(self) -> None:
        while not self._stop_event.is_set():
            if self.simulator_running:
                line = self._build_simulated_line()
                with self.log_path.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
                interval = max(0.1, 1.0 / max(0.5, self.rate_per_sec))
                await asyncio.sleep(interval)
            else:
                await asyncio.sleep(0.3)

    def start(self) -> None:
        """Start background file-tailer and simulator asyncio tasks."""
        if self._tasks:
            return
        self._stop_event.clear()
        self._tasks = [
            asyncio.create_task(self._tail_file_loop(), name="log-tailer"),
            asyncio.create_task(self._simulator_loop(), name="log-simulator"),
        ]

    async def stop(self) -> None:
        """Cancel background tasks cleanly during application shutdown."""
        self._stop_event.set()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

    async def trigger_burst(self, scenario: str, count: int = 12) -> int:
        """Append a burst of logs for a scenario; process inline on Vercel serverless."""
        prev = self.scenario
        self.scenario = scenario
        try:
            lines = [self._build_simulated_line() for _ in range(max(1, min(count, 50)))]
            if IS_VERCEL:
                processed = 0
                for line in lines:
                    if await self.process_raw_line(line):
                        processed += 1
                return processed

            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
            return len(lines)
        finally:
            self.scenario = prev

    def status(self) -> dict[str, Any]:
        """Return current simulator settings, log file path, and active WebSocket client count."""
        return {
            "simulator_running": self.simulator_running,
            "scenario": self.scenario,
            "rate_per_sec": self.rate_per_sec,
            "available_scenarios": SCENARIO_DESCRIPTIONS,
            "log_file": str(self.log_path),
            "connected_ws_clients": len(self.clients),
        }
