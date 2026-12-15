"""Sliding-window Z-Score anomaly detector for real-time server error spikes."""

from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from .config import DetectorSettings


@dataclass
class MetricBucket:
    """Aggregated log and Z-Score telemetry for a single time window."""

    bucket_id: int
    bucket_ts: str
    total_logs: int = 0
    error_logs: int = 0
    warn_logs: int = 0
    z_score: float = 0.0
    baseline_mean: float = 0.0
    baseline_std: float = 0.0
    is_anomaly: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ZScoreAnomalyDetector:
    """Detects sudden bursts in ERROR/CRITICAL log counts against a rolling baseline."""

    def __init__(self, settings: DetectorSettings | None = None) -> None:
        self.settings = settings or DetectorSettings()
        self.history: deque[MetricBucket] = deque(maxlen=max(60, self.settings.window_size * 4))
        self.current_bucket: MetricBucket | None = None
        self.last_alert_by_template: dict[str, float] = {}

    def update_settings(self, new_settings: DetectorSettings) -> None:
        """Apply updated Z-Score thresholds and resize rolling history buffer."""
        self.settings = new_settings
        new_max = max(60, new_settings.window_size * 4)
        self.history = deque(self.history, maxlen=new_max)

    def _bucket_id_for(self, epoch_seconds: float) -> int:
        return int(epoch_seconds // self.settings.bucket_seconds)

    def _bucket_ts_for(self, bucket_id: int) -> str:
        ts = bucket_id * self.settings.bucket_seconds
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace("+00:00", "Z")

    def _compute_z_score(self, current_errors: int) -> tuple[float, float, float]:
        """Compute Z-Score against prior completed buckets with a zero-variance floor."""
        baseline_buckets = list(self.history)[-self.settings.window_size :]
        if len(baseline_buckets) < 3:
            # Cold-start prior avoids division-by-zero before enough baseline buckets exist.
            mean = 0.5
            std = 1.0
            z = (current_errors - mean) / std
            return round(z, 3), round(mean, 3), round(std, 3)

        values = [b.error_logs for b in baseline_buckets]
        mean = sum(values) / len(values)
        variance = sum((v - mean) ** 2 for v in values) / len(values)
        std = math.sqrt(variance)

        # Floor std at 0.5 so quiet periods do not amplify small error fluctuations.
        effective_std = max(std, 0.5)
        z = (current_errors - mean) / effective_std
        return round(z, 3), round(mean, 3), round(std, 3)

    def record_log(
        self,
        level: str,
        template_hash: str,
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        """Ingest a parsed log event, advance time buckets, and evaluate Z-Score spike."""
        now = now_ts if now_ts is not None else time.time()
        bucket_id = self._bucket_id_for(now)
        completed_bucket: MetricBucket | None = None

        if self.current_bucket is None:
            self.current_bucket = MetricBucket(
                bucket_id=bucket_id,
                bucket_ts=self._bucket_ts_for(bucket_id),
            )
        elif bucket_id > self.current_bucket.bucket_id:
            # Finalize previous bucket and backfill quiet gaps up to window_size.
            self.history.append(self.current_bucket)
            completed_bucket = self.current_bucket

            gap = min(bucket_id - self.current_bucket.bucket_id - 1, self.settings.window_size)
            for offset in range(1, gap + 1):
                gap_id = self.current_bucket.bucket_id + offset
                self.history.append(
                    MetricBucket(
                        bucket_id=gap_id,
                        bucket_ts=self._bucket_ts_for(gap_id),
                    )
                )

            self.current_bucket = MetricBucket(
                bucket_id=bucket_id,
                bucket_ts=self._bucket_ts_for(bucket_id),
            )

        self.current_bucket.total_logs += 1
        is_error = level in ("ERROR", "CRITICAL")
        if is_error:
            self.current_bucket.error_logs += 1
        elif level == "WARN":
            self.current_bucket.warn_logs += 1

        z_score, mean, std = self._compute_z_score(self.current_bucket.error_logs)
        self.current_bucket.z_score = z_score
        self.current_bucket.baseline_mean = mean
        self.current_bucket.baseline_std = std

        spike_detected = (
            is_error
            and self.current_bucket.error_logs >= self.settings.min_errors_for_alert
            and z_score >= self.settings.z_threshold
        )

        if spike_detected:
            self.current_bucket.is_anomaly = True
            last_alert = self.last_alert_by_template.get(template_hash, 0.0)
            if (now - last_alert) >= self.settings.cooldown_seconds:
                self.last_alert_by_template[template_hash] = now

        return {
            "bucket": self.current_bucket.to_dict(),
            "completed_bucket": completed_bucket.to_dict() if completed_bucket else None,
            "is_anomaly": spike_detected,
            "should_record_incident": spike_detected,
            "z_score": z_score,
            "baseline_mean": mean,
            "error_count": self.current_bucket.error_logs,
        }
