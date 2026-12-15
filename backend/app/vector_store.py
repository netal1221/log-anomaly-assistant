"""Runbook retrieval store using lightweight TF-IDF cosine similarity (with optional ML mode)."""

from __future__ import annotations

import json
import math
import re
import threading
from collections import Counter
from pathlib import Path
from typing import Any

from .config import CHROMA_DIR, EMBEDDING_MODEL_NAME, ENABLE_HEAVY_ML, RUNBOOKS_FILE_PATH
from .knowledge_seed import INITIAL_RUNBOOKS

TOKEN_RE = re.compile(r"[a-z0-9_]+")
CAMEL_SPLIT_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "into", "when",
    "after", "while", "your", "are", "was", "not", "can", "use", "via",
    "num", "ip", "uuid", "ts", "hex", "path", "val",
}


def _tokenize(text: str) -> list[str]:
    """Extract lowercase unigrams, CamelCase subwords, and bigrams without placeholder tokens."""
    expanded = CAMEL_SPLIT_RE.sub(" ", text)
    subwords = [w for w in TOKEN_RE.findall(expanded.lower()) if w not in STOPWORDS and len(w) > 1]
    raw_words = [w for w in TOKEN_RE.findall(text.lower()) if w not in STOPWORDS and len(w) > 1]
    bigrams = [f"{subwords[i]}_{subwords[i + 1]}" for i in range(len(subwords) - 1)]
    return list(dict.fromkeys(raw_words)) + subwords + bigrams


class _TfIdfRunbookEngine:
    """Zero-dependency TF-IDF + Cosine Similarity runbook retriever."""

    def __init__(self, store_path: Path = RUNBOOKS_FILE_PATH) -> None:
        self.store_path = store_path
        self._runbooks: dict[str, dict[str, Any]] = {}
        self._idf: dict[str, float] = {}
        self._doc_vectors: dict[str, dict[str, float]] = {}
        self._load_or_seed()

    def _load_or_seed(self) -> None:
        if self.store_path.exists():
            try:
                loaded = json.loads(self.store_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list) and loaded:
                    for rb in loaded:
                        self._runbooks[rb["id"]] = rb
                    self._rebuild_index()
                    return
            except Exception:
                pass

        for rb in INITIAL_RUNBOOKS:
            self._runbooks[rb["id"]] = dict(rb)
        self._persist()
        self._rebuild_index()

    def _persist(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(
            json.dumps(list(self._runbooks.values()), indent=2),
            encoding="utf-8",
        )

    def _doc_text(self, rb: dict[str, Any]) -> str:
        return (
            f"{rb.get('title', '')} {rb.get('title', '')} "
            f"{rb.get('category', '')} "
            f"{rb.get('error_pattern', '')} {rb.get('error_pattern', '')} "
            f"{rb.get('root_cause', '')}"
        )

    def _rebuild_index(self) -> None:
        docs = {rb_id: _tokenize(self._doc_text(rb)) for rb_id, rb in self._runbooks.items()}
        num_docs = len(docs)
        if num_docs == 0:
            self._idf = {}
            self._doc_vectors = {}
            return

        df: Counter[str] = Counter()
        for tokens in docs.values():
            df.update(set(tokens))

        self._idf = {
            term: math.log((num_docs + 1) / (freq + 1)) + 1.0
            for term, freq in df.items()
        }

        vectors: dict[str, dict[str, float]] = {}
        for rb_id, tokens in docs.items():
            vectors[rb_id] = self._vectorize(tokens)
        self._doc_vectors = vectors

    def _vectorize(self, tokens: list[str]) -> dict[str, float]:
        if not tokens:
            return {}
        tf = Counter(tokens)
        weighted = {
            term: (1.0 + math.log(count)) * self._idf.get(term, 1.0)
            for term, count in tf.items()
            if term in self._idf
        }
        norm = math.sqrt(sum(v * v for v in weighted.values()))
        if norm == 0.0:
            return {}
        return {term: val / norm for term, val in weighted.items()}

    def upsert(self, rb: dict[str, Any]) -> dict[str, Any]:
        normalized = {
            "id": rb["id"],
            "title": rb["title"],
            "category": rb.get("category", "General"),
            "severity_hint": rb.get("severity_hint", "HIGH"),
            "error_pattern": rb["error_pattern"],
            "root_cause": rb["root_cause"],
            "fix_steps": list(rb.get("fix_steps") or []),
            "prevention": rb.get("prevention", ""),
        }
        self._runbooks[normalized["id"]] = normalized
        self._persist()
        self._rebuild_index()
        return dict(normalized)

    def search(self, query_text: str, top_k: int = 3) -> list[dict[str, Any]]:
        q_vec = self._vectorize(_tokenize(query_text))
        scored: list[tuple[float, dict[str, Any]]] = []
        for rb_id, rb in self._runbooks.items():
            d_vec = self._doc_vectors.get(rb_id, {})
            if q_vec and d_vec:
                # Both vectors are L2-normalized, so dot product equals cosine similarity.
                sim = sum(val * d_vec.get(term, 0.0) for term, val in q_vec.items())
            else:
                sim = 0.0
            sim_clamped = round(max(0.0, min(1.0, sim)), 4)
            item = dict(rb)
            item["cosine_similarity"] = sim_clamped
            scored.append((sim_clamped, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:top_k]]

    def list_all(self) -> list[dict[str, Any]]:
        return [dict(rb) for rb in self._runbooks.values()]

    def count(self) -> int:
        return len(self._runbooks)


class VectorKnowledgeBase:
    """Runbook knowledge base using lightweight TF-IDF cosine search by default.

    Set ``ENABLE_HEAVY_ML=true`` locally (with ``requirements-ml.txt`` installed) to use
    ChromaDB and Sentence-Transformers instead.
    """

    def __init__(
        self,
        *,
        store_path: Path = RUNBOOKS_FILE_PATH,
        enable_heavy_ml: bool | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._heavy_requested = ENABLE_HEAVY_ML if enable_heavy_ml is None else enable_heavy_ml
        self._tfidf = _TfIdfRunbookEngine(store_path=store_path)

        self._chroma_collection = None
        self._model = None
        self._model_name = "tfidf-cosine-v1"
        self._model_status = "ready"
        self._model_error: str | None = None

        if self._heavy_requested:
            self._init_optional_chroma()

    def _init_optional_chroma(self) -> None:
        try:
            import chromadb
            from chromadb.config import Settings as ChromaSettings

            client = chromadb.PersistentClient(
                path=str(CHROMA_DIR),
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            self._chroma_collection = client.get_or_create_collection(
                name="server_runbooks",
                metadata={"hnsw:space": "cosine"},
            )
            self._model_name = EMBEDDING_MODEL_NAME
            self._model_status = "initializing"
            if self._chroma_collection.count() == 0:
                for rb in self._tfidf.list_all():
                    self.upsert_runbook(rb)
        except Exception as exc:  # pragma: no cover - optional heavy ML fallback
            self._chroma_collection = None
            self._model_name = "tfidf-cosine-v1"
            self._model_status = "ready"
            self._model_error = f"Heavy ML disabled (falling back to TF-IDF): {exc}"

    def load_model(self) -> None:
        """Optionally load SentenceTransformer weights when ENABLE_HEAVY_ML is enabled."""
        if not self._heavy_requested or self._chroma_collection is None or self._model is not None:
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
                self._reindex_chroma()
        except Exception as exc:  # pragma: no cover - optional heavy ML fallback
            with self._lock:
                self._chroma_collection = None
                self._model_name = "tfidf-cosine-v1"
                self._model_status = "ready"
                self._model_error = f"SentenceTransformer unavailable (using TF-IDF): {exc}"

    def _chroma_doc_text(self, rb: dict[str, Any]) -> str:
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

    def _reindex_chroma(self) -> None:
        if self._chroma_collection is None or self._model is None:
            return
        runbooks = self._tfidf.list_all()
        if not runbooks:
            return
        ids = [rb["id"] for rb in runbooks]
        docs = [self._chroma_doc_text(rb) for rb in runbooks]
        embeddings = [self._model.encode(d, normalize_embeddings=True).tolist() for d in docs]
        metas = [self._serialize_metadata(rb) for rb in runbooks]
        self._chroma_collection.upsert(ids=ids, documents=docs, embeddings=embeddings, metadatas=metas)

    def upsert_runbook(self, rb: dict[str, Any]) -> dict[str, Any]:
        """Index or update a remediation runbook in the active knowledge base."""
        with self._lock:
            saved = self._tfidf.upsert(rb)
            if self._chroma_collection is not None and self._model is not None:
                doc = self._chroma_doc_text(saved)
                emb = self._model.encode(doc, normalize_embeddings=True).tolist()
                self._chroma_collection.upsert(
                    ids=[saved["id"]],
                    documents=[doc],
                    embeddings=[emb],
                    metadatas=[self._serialize_metadata(saved)],
                )
            return saved

    def search_similar(self, query_text: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Return top-K runbooks ranked by Cosine Similarity (0.0 to 1.0)."""
        with self._lock:
            if self._chroma_collection is not None and self._model is not None:
                count = self._chroma_collection.count()
                if count == 0:
                    return []
                emb = self._model.encode(query_text, normalize_embeddings=True).tolist()
                res = self._chroma_collection.query(
                    query_embeddings=[emb],
                    n_results=min(top_k, count),
                    include=["metadatas", "distances"],
                )
                ids = (res.get("ids") or [[]])[0]
                metas = (res.get("metadatas") or [[]])[0]
                distances = (res.get("distances") or [[]])[0]
                matches: list[dict[str, Any]] = []
                for rb_id, meta, dist in zip(ids, metas, distances):
                    sim = round(max(0.0, min(1.0, 1.0 - float(dist))), 4)
                    item = self._deserialize_metadata(rb_id, meta)
                    item["cosine_similarity"] = sim
                    matches.append(item)
                return matches

            return self._tfidf.search(query_text, top_k=top_k)

    def list_runbooks(self) -> list[dict[str, Any]]:
        """Return all indexed runbooks."""
        with self._lock:
            return self._tfidf.list_all()

    def status(self) -> dict[str, Any]:
        """Return retriever engine readiness and runbook count."""
        with self._lock:
            return {
                "embedding_model": self._model_name,
                "model_status": self._model_status,
                "model_error": self._model_error,
                "runbook_count": self._tfidf.count(),
                "similarity_metric": "cosine",
            }
