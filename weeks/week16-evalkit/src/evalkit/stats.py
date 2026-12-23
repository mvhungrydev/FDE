"""Is B really better than A, or did we get lucky with 32 questions?

The bootstrap answers without formulas: resample the questions with replacement many
times, recompute the difference each time, and read the middle 95% of those
differences. If the interval includes 0, you haven't shown a difference.
Pairs stay together (the same question for A and B), which removes the noise of
easy-versus-hard questions.
"""

from __future__ import annotations

import random  # noqa: F401 - used in TODO 5
from dataclasses import dataclass


@dataclass(frozen=True)
class Interval:
    diff: float  # mean(b) - mean(a)
    low: float
    high: float

    @property
    def significant(self) -> bool:
        return self.low > 0 or self.high < 0


def bootstrap_diff(
    a: list[float], b: list[float], *, n: int = 10_000, seed: int = 16, level: float = 0.95
) -> Interval:
    if len(a) != len(b) or not a:
        raise ValueError("paired scores: same questions, same order")
    # TODO 5: resample question indices with replacement n times; percentile interval
    raise NotImplementedError("TODO 5")
