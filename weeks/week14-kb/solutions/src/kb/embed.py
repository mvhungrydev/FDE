"""Turning text into vectors.

Three embedders behind one interface:
- VoyageEmbedder: a real semantic model (Anthropic recommends Voyage AI; voyage-4
  includes 200M free tokens). Needs VOYAGE_API_KEY.
- HashEmbedder: no model, no network. Words and word pairs hashed into a vector.
  It only matches shared words, so it's a lexical baseline, not semantics.
  Tests and offline work use it, and it shows exactly what semantic models add.
- CachedEmbedder: wraps either, so the same text is never paid for twice.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from collections import Counter  # noqa: F401 - used in TODO 2
from pathlib import Path
from typing import Any, Protocol

import numpy as np

STOP = set(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "my",
        "of",
        "on",
        "or",
        "our",
        "so",
        "that",
        "the",
        "their",
        "them",
        "this",
        "to",
        "was",
        "we",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "you",
        "your",
        "me",
        "us",
    ]
)


class Embedder(Protocol):
    name: str
    dim: int

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...


def normalise(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


def tokens(text: str) -> list[str]:
    """Lowercase words, stop words dropped, a crude stem (claims -> claim)."""
    words = re.findall(r"[a-z0-9$]+", text.lower())
    out = []
    for w in words:
        if w in STOP:
            continue
        for suffix in ("ing", "ed", "es", "s"):
            if len(w) > 4 and w.endswith(suffix):
                w = w[: -len(suffix)]
                break
        out.append(w)
    return out


class HashEmbedder:
    """Feature hashing: each word and each adjacent word pair lands in one of `dim`
    buckets (with a random sign, so collisions cancel out on average)."""

    name = "hash-1024"

    def __init__(self, dim: int = 1024) -> None:
        self.dim = dim

    def _vector(self, text: str) -> np.ndarray:
        toks = tokens(text)
        features = Counter(toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:], strict=False)])
        vec = np.zeros(self.dim, dtype=np.float32)
        for feature, count in features.items():
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] & 1 else -1.0
            vec[bucket] += sign * (1.0 + np.log(count))
        return vec

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return normalise(np.stack([self._vector(t) for t in texts]))

    def embed_query(self, text: str) -> np.ndarray:
        return normalise(self._vector(text)[None, :])[0]


class VoyageEmbedder:
    """Voyage AI embeddings. Documents and queries are embedded differently
    (input_type), which noticeably improves retrieval: always say which is which."""

    MAX_BATCH = 128  # the API allows up to 1,000 texts; smaller batches retry cheaper

    def __init__(self, model: str = "voyage-4", dim: int = 1024, client: Any = None) -> None:
        if client is None:
            import voyageai  # reads VOYAGE_API_KEY

            client = voyageai.Client()
        self.client, self.model, self.dim = client, model, dim
        self.name = f"{model}-{dim}"
        self.total_tokens = 0

    def _embed(self, texts: list[str], input_type: str) -> np.ndarray:
        out = []
        for start in range(0, len(texts), self.MAX_BATCH):
            batch = texts[start : start + self.MAX_BATCH]
            result = self.client.embed(
                batch, model=self.model, input_type=input_type, output_dimension=self.dim
            )
            self.total_tokens += result.total_tokens
            out.extend(result.embeddings)
        return normalise(np.asarray(out, dtype=np.float32))

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return self._embed(texts, "document")

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed([text], "query")[0]


class CachedEmbedder:
    """Remembers every vector by (model, input type, text hash) in SQLite.

    Re-indexing after editing one document only pays for the changed chunks, and a
    recorded eval can replay its query embeddings with no API key."""

    def __init__(self, inner: Embedder, path: str | Path) -> None:
        self.inner, self.name, self.dim = inner, inner.name, inner.dim
        self.con = sqlite3.connect(str(path))
        self.con.execute("CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, vector BLOB)")
        self.hits = self.misses = 0

    def _key(self, kind: str, text: str) -> str:
        return hashlib.sha256(f"{self.name}|{kind}|{text}".encode()).hexdigest()

    def _get_or_embed(self, kind: str, texts: list[str]) -> np.ndarray:
        keys = [self._key(kind, t) for t in texts]
        found: dict[str, np.ndarray] = {}
        for key in keys:
            row = self.con.execute("SELECT vector FROM vectors WHERE key = ?", [key]).fetchone()
            if row:
                found[key] = np.frombuffer(row[0], dtype=np.float32)
        missing = [(k, t) for k, t in zip(keys, texts, strict=True) if k not in found]
        self.hits += len(texts) - len(missing)
        self.misses += len(missing)
        if missing:
            todo = [t for _, t in missing]
            if kind == "query":
                vectors = np.stack([self.inner.embed_query(t) for t in todo])
            else:
                vectors = self.inner.embed_documents(todo)
            for (key, _), vec in zip(missing, vectors, strict=True):
                vec = np.asarray(vec, dtype=np.float32)
                found[key] = vec
                self.con.execute(
                    "INSERT OR REPLACE INTO vectors VALUES (?, ?)", [key, vec.tobytes()]
                )
            self.con.commit()
        return np.stack([found[k] for k in keys])

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return self._get_or_embed("document", texts)

    def embed_query(self, text: str) -> np.ndarray:
        return self._get_or_embed("query", [text])[0]
