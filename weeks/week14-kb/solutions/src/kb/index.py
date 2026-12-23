"""A vector index you can read in one sitting: a matrix and a dot product.

Brute force over normalised vectors is exact and, with numpy, fast enough for the
first hundred thousand chunks or so. Week 15 moves to pgvector when you need a
database's filtering, concurrency and durability. Start simple, measure, then upgrade.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from kb.embed import Embedder
from kb.ingest import Chunk


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


class EmbedderMismatch(RuntimeError):
    """The index was built with one embedder and is being queried with another."""


class VectorIndex:
    def __init__(self, embedder_name: str, chunks: list[Chunk], vectors: np.ndarray) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("one vector per chunk")
        self.embedder_name, self.chunks, self.vectors = embedder_name, chunks, vectors

    @classmethod
    def build(cls, chunks: list[Chunk], embedder: Embedder) -> VectorIndex:
        vectors = embedder.embed_documents([c.embed_text for c in chunks])
        return cls(embedder.name, chunks, np.asarray(vectors, dtype=np.float32))

    def search(
        self, query: np.ndarray, k: int = 5, where: Callable[[Chunk], bool] | None = None
    ) -> list[Hit]:
        """The k chunks most similar to the query vector (cosine: vectors are normalised)."""
        scores = self.vectors @ query.astype(np.float32)
        if where is not None:
            allowed = np.fromiter(
                (where(c) for c in self.chunks), dtype=bool, count=len(self.chunks)
            )
            scores = np.where(allowed, scores, -np.inf)
        k = min(k, int(np.isfinite(scores).sum()))
        if k <= 0:
            return []
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top], kind="stable")]
        return [Hit(self.chunks[i], float(scores[i])) for i in top]

    def save(self, folder: str | Path) -> None:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        np.save(folder / "vectors.npy", self.vectors)
        with (folder / "chunks.jsonl").open("w", encoding="utf-8") as handle:
            for chunk in self.chunks:
                handle.write(json.dumps(asdict(chunk), ensure_ascii=False) + "\n")
        (folder / "manifest.json").write_text(
            json.dumps(
                {
                    "embedder": self.embedder_name,
                    "dim": int(self.vectors.shape[1]),
                    "chunks": len(self.chunks),
                    "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                },
                indent=1,
            )
        )

    @classmethod
    def load(cls, folder: str | Path, embedder: Embedder) -> VectorIndex:
        folder = Path(folder)
        manifest = json.loads((folder / "manifest.json").read_text())
        if manifest["embedder"] != embedder.name:
            raise EmbedderMismatch(
                f"index built with {manifest['embedder']}, queried with {embedder.name}: "
                "vectors from different models are not comparable; rebuild the index"
            )
        chunks = [
            Chunk(**json.loads(line))
            for line in (folder / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        return cls(manifest["embedder"], chunks, np.load(folder / "vectors.npy"))
