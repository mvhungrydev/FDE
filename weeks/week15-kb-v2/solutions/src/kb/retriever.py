"""The production retrieval pipeline, with every stage switchable for evaluation.

question --(rewrite?)--> queries --+--> vector search (filtered) --+
                                   +--> BM25 (filtered) ----------+--> RRF --> rerank? --> top k
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from kb.access import AccessPolicy, Viewer
from kb.bm25 import BM25Index
from kb.embed import Embedder
from kb.fusion import rrf  # noqa: F401 - used in TODO 5
from kb.index import Hit, VectorIndex
from kb.rerank import Reranker


@dataclass(frozen=True)
class Config:
    name: str
    vector: bool = True
    bm25: bool = False
    filters: bool = True
    rerank: bool = False
    rewrite: bool = False
    candidates: int = 30
    k: int = 5


CONFIGS = [
    Config("vector, no filters", filters=False),
    Config("vector"),
    Config("bm25", vector=False, bm25=True),
    Config("hybrid", bm25=True),
    Config("hybrid + rerank", bm25=True, rerank=True),
    Config("hybrid + rewrite + rerank", bm25=True, rerank=True, rewrite=True),
]


class Retriever:
    def __init__(
        self,
        index: VectorIndex,
        embedder: Embedder,
        *,
        reranker: Reranker | None = None,
        rewriter: Callable[[str], list[str]] | None = None,
    ) -> None:
        self.index, self.embedder = index, embedder
        self.bm25 = BM25Index(index.chunks)
        self.policy = AccessPolicy(index.chunks)
        self.reranker, self.rewriter = reranker, rewriter

    def retrieve(self, question: str, viewer: Viewer, config: Config) -> list[Hit]:
        #             query -> fuse when there is more than one ranking -> rerank (if on) -> k
        where = self.policy.where(viewer) if config.filters else None
        queries = self.rewriter(question) if config.rewrite and self.rewriter else [question]
        rankings = []
        for query in queries:
            if config.vector:
                rankings.append(
                    self.index.search(self.embedder.embed_query(query), config.candidates, where)
                )
            if config.bm25:
                rankings.append(self.bm25.search(query, config.candidates, where))
        hits = rankings[0] if len(rankings) == 1 else rrf(rankings, limit=config.candidates)
        if config.rerank and self.reranker is not None:
            hits = self.reranker.rerank(question, hits, config.k)
        return hits[: config.k]
