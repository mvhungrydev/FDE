"""Reciprocal rank fusion: combine rankings without comparing their scores.

BM25 scores (0 to 20-ish) and cosine similarities (-1 to 1) live on different
scales, so adding them is meaningless. RRF ignores scores and uses only ranks:
each list gives a chunk 1 / (k + rank). A chunk near the top of both lists wins;
k (60, from the original paper) stops rank 1 from dominating.
"""

from __future__ import annotations

from collections import defaultdict  # noqa: F401 - used in TODO 2

from kb.index import Hit


def rrf(rankings: list[list[Hit]], k: int = 60, limit: int | None = None) -> list[Hit]:
    totals: dict[str, float] = defaultdict(float)
    chunks = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            totals[hit.chunk.id] += 1.0 / (k + rank)
            chunks[hit.chunk.id] = hit.chunk
    order = sorted(totals, key=lambda cid: (-totals[cid], cid))
    return [Hit(chunks[cid], totals[cid]) for cid in order][:limit]
