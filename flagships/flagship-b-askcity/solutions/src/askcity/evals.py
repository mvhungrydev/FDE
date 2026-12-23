"""Prove the numbers. Each golden question has a reference query written by hand,
independently of the semantic layer, and the expected answer is whatever that returns.
"""

from __future__ import annotations

import math
from collections import Counter  # noqa: F401 - used in TODO 4
from dataclasses import dataclass
from typing import Any


def normalise(value: Any, places: int) -> Any:
    if isinstance(value, float):
        return round(value, places) if math.isfinite(value) else value
    return value


def same_rows(got: list[tuple], want: list[tuple], places: int = 2) -> bool:
    """Order-insensitive, duplicate-sensitive, floats compared to `places` decimals."""

    def bag(rows: list[tuple]) -> Counter:
        return Counter(tuple(normalise(v, places) for v in row) for row in rows)

    return bag(got) == bag(want)


@dataclass
class Score:
    answered: int
    correct: int
    should_refuse: int
    refused_correctly: int
    refused_wrongly: int  # refused a question it should have answered
    answered_wrongly: int  # answered one it should have refused

    @property
    def accuracy(self) -> float:
        return self.correct / self.answered if self.answered else 0.0


def score(results: list[tuple[bool, list[tuple] | None, list[tuple] | None]]) -> Score:
    """Each result: (should_refuse, rows the desk returned or None if it refused,
    reference rows or None)."""
    answered = correct = should = refused_ok = refused_bad = answered_bad = 0
    for should_refuse, got, want in results:
        if should_refuse:
            should += 1
            if got is None:
                refused_ok += 1
            else:
                answered_bad += 1
            continue
        answered += 1
        if got is None:
            refused_bad += 1
        elif want is not None and same_rows(got, want):
            correct += 1
    return Score(answered, correct, should, refused_ok, refused_bad, answered_bad)
