"""Sentence embeddings + FAISS vector index for complaint similarity.

- Embeddings come from a dedicated embedding model (Sentence Transformers), never from the chat LLM.
- Vectors are L2-normalised float32, so inner product == cosine similarity.
- MySQL (``ticket_embeddings``) is the source of truth. The FAISS index is an in-process cache rebuilt
  from MySQL on first use; it is exact (``IndexFlatIP``). For very large corpora switch to an approximate
  index (IVF/HNSW) or a vector database; callers only use ``search``/``add``.
"""
import hashlib
import logging
import threading
from abc import ABC, abstractmethod

import numpy as np
from flask import current_app

log = logging.getLogger("support.embeddings")


class EmbeddingError(Exception):
    """The embedding model is unavailable or failed."""


class EmbeddingProvider(ABC):
    name: str
    dim: int

    @abstractmethod
    def encode(self, texts: list[str]) -> np.ndarray:
        """Return an (n, dim) float32 array of L2-normalised vectors."""


class SentenceTransformerProvider(EmbeddingProvider):
    def __init__(self, model_name: str):
        self.name = model_name
        self._model = None
        self._lock = threading.Lock()
        self.dim = 0

    def _load(self):
        with self._lock:
            if self._model is None:
                try:
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(self.name, device="cpu")
                    self.dim = int(self._model.get_sentence_embedding_dimension())
                except Exception as e:  # missing package, download failure, corrupt cache ...
                    raise EmbeddingError(f"Could not load embedding model '{self.name}': {type(e).__name__}") from e
        return self._model

    def encode(self, texts):
        model = self._load()
        try:
            vecs = model.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True,
                                batch_size=32, show_progress_bar=False)
        except Exception as e:
            raise EmbeddingError(f"Embedding failed: {type(e).__name__}") from e
        return np.asarray(vecs, dtype=np.float32)


_providers: dict[str, EmbeddingProvider] = {}
_override: EmbeddingProvider | None = None  # tests inject failing/fake providers here


def set_override(provider: EmbeddingProvider | None):
    global _override
    _override = provider


def get_provider() -> EmbeddingProvider:
    if _override is not None:
        return _override
    cfg = current_app.config
    kind = cfg.get("EMBEDDING_PROVIDER", "sentence-transformers")
    if kind == "disabled":
        raise EmbeddingError("Embedding provider is disabled (EMBEDDING_PROVIDER=disabled)")
    if kind != "sentence-transformers":
        raise EmbeddingError(f"Unknown embedding provider '{kind}'")
    name = cfg["EMBEDDING_MODEL"]
    if name not in _providers:
        _providers[name] = SentenceTransformerProvider(name)
    return _providers[name]


def complaint_text(subject: str, description: str) -> str:
    return f"{subject.strip()}. {description.strip()}"[:4000]


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def to_blob(vec: np.ndarray) -> bytes:
    return np.asarray(vec, dtype="<f4").tobytes()


def from_blob(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype="<f4")


class VectorIndex:
    """Thread-safe FAISS cache keyed by ticket id, lazily (re)built from MySQL for one model."""

    def __init__(self):
        self._lock = threading.RLock()
        self._index = None
        self._model = None
        self._dim = None

    def reset(self):
        with self._lock:
            self._index, self._model, self._dim = None, None, None

    @property
    def size(self) -> int:
        with self._lock:
            return int(self._index.ntotal) if self._index is not None else 0

    def _new(self, dim):
        import faiss

        return faiss.IndexIDMap2(faiss.IndexFlatIP(dim))

    def ensure_loaded(self, model_name: str):
        from ..extensions import db
        from ..models import TicketEmbedding

        with self._lock:
            if self._index is not None and self._model == model_name:
                return
            rows = (db.session.query(TicketEmbedding.request_id, TicketEmbedding.dim, TicketEmbedding.vector)
                    .filter(TicketEmbedding.model_name == model_name).all())
            dim = rows[0][1] if rows else None
            self._model, self._dim = model_name, dim
            self._index = self._new(dim) if dim else None
            if rows:
                ids = np.array([r[0] for r in rows], dtype=np.int64)
                mat = np.vstack([from_blob(r[2]) for r in rows]).astype(np.float32)
                self._index.add_with_ids(mat, ids)
            log.info("FAISS index built for %s: %s vectors", model_name, len(rows))

    def add(self, request_id: int, vec: np.ndarray):
        with self._lock:
            if self._index is None:
                self._dim = int(vec.shape[-1])
                self._index = self._new(self._dim)
            ids = np.array([request_id], dtype=np.int64)
            self._index.remove_ids(ids)  # idempotent update
            self._index.add_with_ids(vec.reshape(1, -1).astype(np.float32), ids)

    def search(self, vec: np.ndarray, k: int) -> list[tuple[int, float]]:
        with self._lock:
            if self._index is None or self._index.ntotal == 0:
                return []
            k = min(k, int(self._index.ntotal))
            scores, ids = self._index.search(vec.reshape(1, -1).astype(np.float32), k)
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0], strict=True) if i != -1]


index = VectorIndex()
