"""Regex log parsing, diagnostic entity extraction, and token normalization."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any


# Primary structured format: 2026-12-14T15:35:01.123Z [ERROR] [db-service] Message...
STRUCTURED_LOG_RE = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)\s+"
    r"\[(?P<level>[A-Z]+)\]\s+"
    r"\[(?P<service>[^\]]+)\]\s+"
    r"(?P<message>.+)$"
)

# Fallback severity extraction for unstructured logs (syslog, plain tracebacks, etc.)
FALLBACK_LEVEL_RE = re.compile(
    r"\b(?P<level>CRITICAL|FATAL|ERROR|ERR|WARN|WARNING|INFO|DEBUG)\b",
    re.IGNORECASE,
)

# Applied in specificity order so UUIDs/IPs/KV tokens are masked before generic numbers.
UUID_RE = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)
ISO_TS_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\b")
IP_PORT_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?\b")
HEX_RE = re.compile(r"\b0x[0-9a-f]+\b|\b[0-9a-f]{16,}\b", re.IGNORECASE)
WIN_PATH_RE = re.compile(r"[A-Za-z]:\\(?:[^\\\s]+\\)*[^\\\s]*")
UNIX_PATH_RE = re.compile(r"(?<!\w)/(?:[\w.\-]+/)*[\w.\-]+")
KV_TOKEN_RE = re.compile(
    r"\b(req_id|request_id|trace_id|user_id|session_id|pid|port|worker)=([^\s,;]+)",
    re.IGNORECASE,
)
NUM_RE = re.compile(r"\b\d+(?:\.\d+)?(?:ms|s|MB|GB|KB|%)?\b")

LEVEL_ALIASES = {
    "ERR": "ERROR",
    "WARNING": "WARN",
    "FATAL": "CRITICAL",
}


@dataclass
class ParsedLog:
    """Structured representation of a parsed and normalized server log line."""

    timestamp: str
    level: str
    service: str
    message: str
    normalized_template: str
    template_hash: str
    entities: dict[str, list[str]]
    raw: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_entities(message: str) -> dict[str, list[str]]:
    """Extract unique IP endpoints, UUIDs, and filesystem paths from a log message."""
    ips = IP_PORT_RE.findall(message)
    uuids = UUID_RE.findall(message)
    paths = WIN_PATH_RE.findall(message) + UNIX_PATH_RE.findall(message)
    return {
        "ips": list(dict.fromkeys(ips))[:5],
        "uuids": list(dict.fromkeys(uuids))[:3],
        "paths": list(dict.fromkeys(paths))[:3],
    }


def normalize_message(message: str) -> str:
    """Replace dynamic tokens with typed placeholders for consistent semantic matching."""
    text = UUID_RE.sub("<UUID>", message)
    text = ISO_TS_RE.sub("<TS>", text)
    text = IP_PORT_RE.sub("<IP>", text)
    text = KV_TOKEN_RE.sub(r"\1=<VAL>", text)
    text = HEX_RE.sub("<HEX>", text)
    text = WIN_PATH_RE.sub("<PATH>", text)
    text = UNIX_PATH_RE.sub("<PATH>", text)
    text = NUM_RE.sub("<NUM>", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_log_line(raw_line: str) -> ParsedLog | None:
    """Parse a raw log line into structured fields, normalized template, and entities."""
    cleaned = raw_line.strip()
    if not cleaned:
        return None

    match = STRUCTURED_LOG_RE.match(cleaned)
    if match:
        timestamp = match.group("timestamp")
        raw_level = match.group("level").upper()
        level = LEVEL_ALIASES.get(raw_level, raw_level)
        service = match.group("service").strip()
        message = match.group("message").strip()
    else:
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        lvl_match = FALLBACK_LEVEL_RE.search(cleaned)
        raw_level = lvl_match.group("level").upper() if lvl_match else "INFO"
        level = LEVEL_ALIASES.get(raw_level, raw_level)
        service = "unknown-service"
        message = cleaned

    normalized = normalize_message(message)
    template_key = f"{service}:{normalized}"
    # Non-cryptographic deterministic identifier used for incident grouping.
    template_hash = hashlib.sha1(template_key.encode("utf-8")).hexdigest()[:12]

    return ParsedLog(
        timestamp=timestamp,
        level=level,
        service=service,
        message=message,
        normalized_template=normalized,
        template_hash=template_hash,
        entities=extract_entities(message),
        raw=cleaned,
    )
