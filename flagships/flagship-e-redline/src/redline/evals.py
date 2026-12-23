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
    # TODO 5: per clause type, match each gold span to at most one prediction of the
    raise NotImplementedError("TODO 5")
