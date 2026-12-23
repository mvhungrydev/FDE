"""BM25: the keyword ranking behind most search engines, in 40 lines.

Vectors match meaning; BM25 matches words. It wins on exact tokens that embeddings
blur (SH-0007147, UN1263, "Carta Porte", "$35"), and it needs no model at all.
Each query term adds idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len / avg_len)):
rare words count more (idf), repeats count less and less (k1), and long chunks
don't win just by being long (b).
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable

import numpy as np

from kb.embed import tokens
from kb.index import Hit
from kb.ingest import Chunk


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks, self.k1, self.b = chunks, k1, b
        self.tf = [Counter(tokens(c.embed_text)) for c in chunks]
        self.lengths = np.array([sum(t.values()) for t in self.tf], dtype=np.float64)
        self.avg_len = float(self.lengths.mean()) if len(chunks) else 0.0
        self.df = Counter(term for t in self.tf for term in t)
        self.n = len(chunks)

    def idf(self, term: str) -> float:
        df = self.df.get(term, 0)
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5))

    def scores(self, query: str) -> np.ndarray:
        out = np.zeros(self.n, dtype=np.float64)
        norm = self.k1 * (1 - self.b + self.b * self.lengths / (self.avg_len or 1.0))
        for term in set(tokens(query)):
            if term not in self.df:
                continue
            tf = np.array([t.get(term, 0) for t in self.tf], dtype=np.float64)
            out += self.idf(term) * tf * (self.k1 + 1) / (tf + norm)
        return out

    def search(
        self, query: str, k: int = 5, where: Callable[[Chunk], bool] | None = None
    ) -> list[Hit]:
        scores = self.scores(query)
        order = np.argsort(-scores, kind="stable")
        hits = []
        for i in order:
            if scores[i] <= 0:
                break
            if where is None or where(self.chunks[i]):
                hits.append(Hit(self.chunks[i], float(scores[i])))
                if len(hits) == k:
                    break
        return hits
