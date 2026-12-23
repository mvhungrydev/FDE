"""Precision and recall per clause type, against expert-labelled spans (CUAD style)."""

from __future__ import annotations

from collections import defaultdict  # noqa: F401 - used in TODO 5
from dataclasses import dataclass

from redline.cite import Span


def overlap(a: Span, b: Span) -> float:
    """Shared characters as a share of the shorter span."""
    shared = min(a.end, b.end) - max(a.start, b.start)
    return max(0, shared) / min(a.end - a.start, b.end - b.start)


@dataclass(frozen=True)
class TypeScore:
    clause_type: str
    precision: float
    recall: float
    true_positives: int
    predicted: int
    labelled: int


def score(
    predicted: list[tuple[str, Span]], gold: list[tuple[str, Span]], threshold: float = 0.5
) -> dict[str, TypeScore]:
    # same type with overlap >= threshold; precision and recall are 0 when undefined
    by_type: dict[str, tuple[list[Span], list[Span]]] = defaultdict(lambda: ([], []))
    for t, s in predicted:
        by_type[t][0].append(s)
    for t, s in gold:
        by_type[t][1].append(s)
    out = {}
    for t, (preds, golds) in sorted(by_type.items()):
        used: set[int] = set()
        hits = 0
        for g in golds:
            for i, p in enumerate(preds):
                if i not in used and overlap(p, g) >= threshold:
                    used.add(i)
                    hits += 1
                    break
        out[t] = TypeScore(
            t,
            hits / len(preds) if preds else 0.0,
            hits / len(golds) if golds else 0.0,
            hits,
            len(preds),
            len(golds),
        )
    return out
