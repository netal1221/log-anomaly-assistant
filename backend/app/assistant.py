"""Troubleshooting assistant combining runbook retrieval matches, Regex entities, and optional LLM."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

from .vector_store import VectorKnowledgeBase


class IncidentAssistant:
    """AI troubleshooting assistant combining runbook retrieval, Regex context, and optional LLM."""

    def __init__(self, kb: VectorKnowledgeBase) -> None:
        self.kb = kb

    def _build_local_rag_reply(
        self,
        incident: dict[str, Any],
        question: str,
        matches: list[dict[str, Any]],
    ) -> str:
        top = matches[0] if matches else None
        q = question.lower().strip()
        entities = incident.get("entities") or {}
        ips = entities.get("ips") or []
        paths = entities.get("paths") or []

        header = (
            f"**Incident #{incident['id']} (`{incident['service']}`)** — "
            f"Z-Score `{incident['z_score']}` ({incident['error_count']} errors vs "
            f"baseline `{incident['baseline_mean']}/window`)."
        )

        if not top:
            return (
                f"{header}\n\n"
                "No close runbook match was found in the runbook knowledge base yet. "
                f"Normalized pattern: `{incident['normalized_template']}`.\n"
                "Recommended next step: inspect service logs around the spike timestamp and "
                "save a new runbook once you identify the root cause."
            )

        sim_pct = round(top.get("cosine_similarity", 0.0) * 100, 1)
        steps_md = "\n".join(f"{i}. {s}" for i, s in enumerate(top.get("fix_steps", []), start=1))
        entity_note = ""
        if ips or paths:
            parts = []
            if ips:
                parts.append(f"Detected endpoints/IPs: `{', '.join(ips)}`")
            if paths:
                parts.append(f"Paths: `{', '.join(paths)}`")
            entity_note = "\n\n**Extracted Regex Entities:** " + " | ".join(parts)

        if any(word in q for word in ("why", "cause", "root", "reason", "explain")):
            return (
                f"{header}\n\n"
                f"**Best Match:** {top['title']} (`{sim_pct}%` cosine similarity)\n"
                f"**Likely Root Cause:** {top['root_cause']}"
                f"{entity_note}\n\n"
                f"**Normalized Pattern:** `{incident['normalized_template']}`"
            )

        if any(word in q for word in ("prevent", "future", "long-term", "avoid")):
            return (
                f"**Prevention Strategy for {top['title']}** (`{sim_pct}%` match):\n\n"
                f"- {top.get('prevention', 'Add monitoring alerts and graceful circuit breaking.')}\n"
                f"- Current alert fired at Z-Score `{incident['z_score']}`; keep cooldown/threshold tuned to avoid repeat storms."
            )

        if any(word in q for word in ("command", "fix", "step", "resolve", "how")):
            return (
                f"**Remediation Plan — {top['title']}** (`{sim_pct}%` cosine match)\n\n"
                f"{steps_md}"
                f"{entity_note}\n\n"
                f"**Prevention:** {top.get('prevention', '')}"
            )

        alt_lines = ""
        if len(matches) > 1:
            alts = [
                f"- {m['title']} (`{round(m.get('cosine_similarity', 0.0) * 100, 1)}%`)"
                for m in matches[1:]
            ]
            alt_lines = "\n\n**Secondary Semantic Matches:**\n" + "\n".join(alts)

        return (
            f"{header}\n\n"
            f"**Top Runbook Match:** {top['title']} (`{sim_pct}%` cosine similarity)\n"
            f"**Root Cause:** {top['root_cause']}\n\n"
            f"**Suggested Fix Steps:**\n{steps_md}"
            f"{entity_note}"
            f"{alt_lines}"
        )

    def _try_optional_llm(
        self,
        incident: dict[str, Any],
        question: str,
        matches: list[dict[str, Any]],
    ) -> str | None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            return None

        context = {
            "incident": {
                "service": incident["service"],
                "severity": incident["severity"],
                "z_score": incident["z_score"],
                "error_count": incident["error_count"],
                "baseline_mean": incident["baseline_mean"],
                "raw_sample": incident["raw_sample"],
                "normalized_template": incident["normalized_template"],
                "entities": incident.get("entities"),
            },
            "top_runbooks": matches,
        }
        payload = {
            "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an expert SRE/AIOps assistant. Use the provided Z-score anomaly "
                        "telemetry and cosine-matched runbooks to give concise, actionable diagnosis."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Context:\n{json.dumps(context)}\n\nQuestion: {question}",
                },
            ],
            "temperature": 0.2,
        }
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["choices"][0]["message"]["content"]
        except Exception:
            return None

    def answer(self, incident: dict[str, Any], question: str) -> dict[str, Any]:
        """Generate a root-cause and remediation answer for an incident question."""
        query = f"{incident['service']} {incident['normalized_template']} {question}"
        matches = self.kb.search_similar(query, top_k=3)
        llm_reply = self._try_optional_llm(incident, question, matches)
        reply = llm_reply or self._build_local_rag_reply(incident, question, matches)
        return {
            "reply": reply,
            "matches": matches,
            "mode": "openai_rag" if llm_reply else "local_tfidf_rag",
        }
