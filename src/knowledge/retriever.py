"""Hybrid RAG retriever (FAISS dense vector + keyword overlap) with threshold gating."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from pydantic import BaseModel, Field

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
try:
    import faiss
except (ImportError, OSError):  # pragma: no cover
    faiss = None  # type: ignore[assignment]

from src.core.logging import get_logger

logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "have",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "was",
    "we",
    "what",
    "with",
}


class KnowledgeChunk(BaseModel):
    """Single indexed knowledge chunk."""

    source_id: str
    doc_name: str
    section: str
    content: str
    score: float = 0.0


class RetrievalResult(BaseModel):
    """Result of a knowledge base search, with low-confidence signal."""

    query: str
    chunks: list[KnowledgeChunk] = Field(default_factory=list)
    low_confidence: bool = False
    top_score: float = 0.0


class Embedder(Protocol):
    """Embedding backend interface."""

    @property
    def dim(self) -> int: ...

    def embed(self, texts: list[str]) -> np.ndarray: ...


class HashingEmbedder:
    """Deterministic zero-network hashing embedder for fast offline tests."""

    def __init__(self, dim: int = 384) -> None:
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = np.zeros((len(texts), self._dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            tokens = _tokenize(text)
            for tok in tokens:
                digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
                bucket = int.from_bytes(digest[:4], "little") % self._dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vectors[row_idx, bucket] += sign
            norm = float(np.linalg.norm(vectors[row_idx]))
            if norm > 0.0:
                vectors[row_idx] /= norm
        return vectors


class FastEmbedder:
    """ONNX fastembed embedder (lightweight, fits ~512 MB RAM)."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name=model_name)
        self._dim = 384

    @property
    def dim(self) -> int:
        return self._dim

    def embed(self, texts: list[str]) -> np.ndarray:
        embeddings = list(self._model.embed(texts))
        arr = np.asarray(embeddings, dtype=np.float32)
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms = np.where(norms == 0.0, 1.0, norms)
        return arr / norms


def _tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1]


def chunk_markdown_file(path: Path) -> list[KnowledgeChunk]:
    """Split a markdown document by level-2 headings into compact chunks."""
    text = path.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^##\s+", text)
    chunks: list[KnowledgeChunk] = []
    for idx, raw_sec in enumerate(sections):
        cleaned = raw_sec.strip()
        if not cleaned:
            continue
        lines = cleaned.splitlines()
        heading = lines[0].lstrip("# ").strip() if lines else path.stem
        content = cleaned if idx == 0 else f"## {cleaned}"
        chunks.append(
            KnowledgeChunk(
                source_id=f"{path.name}#chunk-{idx}",
                doc_name=path.name,
                section=heading,
                content=content,
            )
        )
    return chunks


class NumpyFlatIPIndex:
    """Exact inner-product fallback index when FAISS native DLL is unavailable."""

    def __init__(self, vectors: np.ndarray) -> None:
        self.vectors = vectors.astype(np.float32)

    def search(self, query: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        scores = query.astype(np.float32) @ self.vectors.T
        top_k = min(k, self.vectors.shape[0])
        idx = np.argsort(-scores, axis=1)[:, :top_k]
        top_scores = np.take_along_axis(scores, idx, axis=1)
        return top_scores, idx


class HybridRetriever:
    """FAISS + keyword overlap hybrid retriever with persistent index and threshold."""

    def __init__(
        self,
        knowledge_dir: Path,
        index_dir: Path,
        similarity_threshold: float = 0.35,
        embedder: Embedder | None = None,
    ) -> None:
        self.knowledge_dir = knowledge_dir
        self.index_dir = index_dir
        self.similarity_threshold = similarity_threshold
        self.embedder: Embedder = embedder or FastEmbedder()
        self._chunks: list[KnowledgeChunk] = []
        self._index: Any = None

    @property
    def is_ready(self) -> bool:
        return self._index is not None and len(self._chunks) > 0

    def build_index(self) -> int:
        """Read all markdown docs, embed chunks, and persist FAISS index + metadata."""
        self.index_dir.mkdir(parents=True, exist_ok=True)
        chunks: list[KnowledgeChunk] = []
        if self.knowledge_dir.exists():
            for md_file in sorted(self.knowledge_dir.glob("*.md")):
                chunks.extend(chunk_markdown_file(md_file))

        if not chunks:
            self._chunks = []
            self._index = None
            return 0

        vectors = self.embedder.embed([c.content for c in chunks])
        if faiss is not None:
            index: Any = faiss.IndexFlatIP(vectors.shape[1])
            index.add(vectors)
            faiss.write_index(index, str(self.index_dir / "knowledge.faiss"))
        else:
            index = NumpyFlatIPIndex(vectors)
            np.save(str(self.index_dir / "knowledge.npy"), vectors)

        meta_payload = [c.model_dump(exclude={"score"}) for c in chunks]
        (self.index_dir / "chunks.json").write_text(
            json.dumps(meta_payload, indent=2), encoding="utf-8"
        )

        self._chunks = chunks
        self._index = index
        logger.info("Built knowledge index with %d chunks", len(chunks))
        return len(chunks)

    def load_or_build(self) -> int:
        """Load persisted FAISS index if present, otherwise build from knowledge_dir."""
        faiss_path = self.index_dir / "knowledge.faiss"
        npy_path = self.index_dir / "knowledge.npy"
        meta_path = self.index_dir / "chunks.json"
        if meta_path.exists() and faiss is not None and faiss_path.exists():
            self._index = faiss.read_index(str(faiss_path))
            raw_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            self._chunks = [KnowledgeChunk(**item) for item in raw_meta]
            return len(self._chunks)
        if meta_path.exists() and npy_path.exists():
            vectors = np.load(str(npy_path))
            self._index = NumpyFlatIPIndex(vectors)
            raw_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            self._chunks = [KnowledgeChunk(**item) for item in raw_meta]
            return len(self._chunks)
        return self.build_index()

    def search(self, query: str, top_k: int = 4) -> RetrievalResult:
        """Run hybrid vector + keyword search and flag low-confidence outcomes."""
        if not query.strip():
            return RetrievalResult(query=query, chunks=[], low_confidence=True, top_score=0.0)

        if not self.is_ready:
            self.load_or_build()

        if not self.is_ready or self._index is None:
            return RetrievalResult(query=query, chunks=[], low_confidence=True, top_score=0.0)

        q_vec = self.embedder.embed([query])
        candidate_k = min(len(self._chunks), max(top_k * 3, 10))
        dense_scores, indices = self._index.search(q_vec, candidate_k)

        q_tokens = set(_tokenize(query))
        scored: list[KnowledgeChunk] = []
        for rank_idx, chunk_idx in enumerate(indices[0]):
            if chunk_idx < 0 or chunk_idx >= len(self._chunks):
                continue
            chunk = self._chunks[chunk_idx]
            dense = max(0.0, float(dense_scores[0][rank_idx]))
            c_tokens = set(_tokenize(chunk.content))
            if q_tokens:
                overlap = len(q_tokens & c_tokens) / math.sqrt(len(q_tokens))
                kw_score = min(1.0, overlap)
            else:
                kw_score = 0.0
            hybrid = round(0.55 * dense + 0.45 * kw_score, 4)
            scored.append(chunk.model_copy(update={"score": hybrid}))

        scored.sort(key=lambda c: c.score, reverse=True)
        top_chunks = [c for c in scored[:top_k] if c.score >= self.similarity_threshold]
        top_score = scored[0].score if scored else 0.0
        low_conf = len(top_chunks) == 0 or top_score < self.similarity_threshold

        return RetrievalResult(
            query=query,
            chunks=top_chunks,
            low_confidence=low_conf,
            top_score=top_score,
        )
