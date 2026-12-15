"""ChromaDB vector store backed by Sentence-Transformers cosine similarity search."""

from __future__ import annotations

import hashlib
import math
import re
import threading
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from .config import CHROMA_DIR, EMBEDDING_MODEL_NAME
from .knowledge_seed import INITIAL_RUNBOOKS

TOKEN_RE = re.compile(r"[a-z0-9_]+")


class VectorKnowledgeBase:
    """ChromaDB + Sentence-Transformers semantic runbook retriever using Cosine Similarity."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._client = chromadb.PersistentClient(
            path=str(CHROMA_DIR),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name="server_runbooks",
            metadata={"hnsw:space": "cosine"},
        )
        self._model = None
        self._model_status = "initializing"
        self._model_error: str | None = None
        self._ensure_seeded()

    def load_model(self) -> None:
        """Load SentenceTransformer model off-lock so queries stay non-blocking."""
        if self._model is not None:
            return
        try:
            from sentence_transformers import SentenceTransformer

            try:
                loaded = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
            except Exception:
                loaded = SentenceTransformer(EMBEDDING_MODEL_NAME)

            with self._lock:
                self._model = loaded
                self._model_status = "ready"
                self._model_error = None
                self._reindex_all()
        except Exception as exc:  # pragma: no cover - offline fallback
            with self._lock:
                self._model_status = "fallback_hash"
                self._model_error = str(exc)

    def _fallback_embed(self, text: str, dim: int = 384) -> list[float]:
        """Deterministic normalized token-hash vector if transformer weights are unavailable."""
        vec = [0.0] * dim
        tokens = TOKEN_RE.findall(text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % dim
            sign = 1.0 if (digest[2] % 2 == 0) else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed(self, text: str) -> list[float]:
        """Encode text into a normalized 384-d vector (uses fallback hash until model loads)."""
        with self._lock:
            if self._model is not None:
                vec = self._model.encode(text, normalize_embeddings=True)
                return vec.tolist()
            return self._fallback_embed(text)

    def _runbook_doc_text(self, rb: dict[str, Any]) -> str:
        return (
            f"{rb['title']} | {rb['category']} | "
            f"Pattern: {rb['error_pattern']} | Cause: {rb['root_cause']}"
        )

    def _serialize_metadata(self, rb: dict[str, Any]) -> dict[str, Any]:
        return {
            "title": rb["title"],
            "category": rb["category"],
            "severity_hint": rb.get("severity_hint", "HIGH"),
            "error_pattern": rb["error_pattern"],
            "root_cause": rb["root_cause"],
            "fix_steps": "\n".join(rb["fix_steps"]),
            "prevention": rb.get("prevention", ""),
        }

    def _deserialize_metadata(self, rb_id: str, meta: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": rb_id,
            "title": meta.get("title", ""),
            "category": meta.get("category", "General"),
            "severity_hint": meta.get("severity_hint", "HIGH"),
            "error_pattern": meta.get("error_pattern", ""),
            "root_cause": meta.get("root_cause", ""),
            "fix_steps": [s for s in (meta.get("fix_steps") or "").split("\n") if s.strip()],
            "prevention": meta.get("prevention", ""),
        }

    def _ensure_seeded(self) -> None:
        if self._collection.count() > 0:
            return
        for rb in INITIAL_RUNBOOKS:
            self.upsert_runbook(rb)

    def _reindex_all(self) -> None:
        existing = self._collection.get()
        ids = existing.get("ids") or []
        metas = existing.get("metadatas") or []
        if not ids:
            return
        docs = []
        embeddings = []
        for rb_id, meta in zip(ids, metas):
            rb = self._deserialize_metadata(rb_id, meta)
            doc = self._runbook_doc_text(rb)
            docs.append(doc)
            embeddings.append(self.embed(doc))
        self._collection.upsert(
            ids=ids,
            documents=docs,
            embeddings=embeddings,
            metadatas=metas,
        )

    def upsert_runbook(self, rb: dict[str, Any]) -> dict[str, Any]:
        """Embed and insert or update a remediation runbook in ChromaDB."""
        doc = self._runbook_doc_text(rb)
        emb = self.embed(doc)
        meta = self._serialize_metadata(rb)
        with self._lock:
            self._collection.upsert(
                ids=[rb["id"]],
                documents=[doc],
                embeddings=[emb],
                metadatas=[meta],
            )
        return self._deserialize_metadata(rb["id"], meta)

    def search_similar(self, query_text: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Query ChromaDB via cosine distance and convert to cosine similarity (0..1)."""
        count = self._collection.count()
        if count == 0:
            return []
        emb = self.embed(query_text)
        res = self._collection.query(
            query_embeddings=[emb],
            n_results=min(top_k, count),
            include=["metadatas", "distances"],
        )
        ids = (res.get("ids") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        distances = (res.get("distances") or [[]])[0]

        matches: list[dict[str, Any]] = []
        for rb_id, meta, dist in zip(ids, metas, distances):
            # ChromaDB cosine distance = 1 - cosine_similarity
            similarity = round(max(0.0, min(1.0, 1.0 - float(dist))), 4)
            item = self._deserialize_metadata(rb_id, meta)
            item["cosine_similarity"] = similarity
            matches.append(item)
        return matches

    def list_runbooks(self) -> list[dict[str, Any]]:
        """Return all indexed runbooks from the ChromaDB collection."""
        res = self._collection.get(include=["metadatas"])
        ids = res.get("ids") or []
        metas = res.get("metadatas") or []
        return [self._deserialize_metadata(rb_id, meta) for rb_id, meta in zip(ids, metas)]

    def status(self) -> dict[str, Any]:
        """Return embedding model readiness and vector collection metadata."""
        return {
            "embedding_model": EMBEDDING_MODEL_NAME,
            "model_status": self._model_status,
            "model_error": self._model_error,
            "runbook_count": self._collection.count(),
            "similarity_metric": "cosine",
        }
