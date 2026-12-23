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

    # TODO 4: normalise every value, then compare as multisets
    raise NotImplementedError("TODO 4")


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
    # TODO 5: count the six numbers; accuracy is over questions that should be answered
    raise NotImplementedError("TODO 5")
