"""Limits that end a run before it gets expensive, slow or stuck.

Check before each model call, with the *worst case* of that call included: a budget you
only check afterwards is a budget you have already broken.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field


class BudgetExceeded(Exception):
    def __init__(self, limit: str, detail: str) -> None:
        super().__init__(f"{limit}: {detail}")
        self.limit = limit


@dataclass
class Budget:
    max_model_calls: int = 12
    max_cost: float = 0.25  # dollars for the whole run
    max_seconds: float = 120.0
    max_calls_per_tool: int = 8  # one tool hammered is usually a stuck agent
    clock: Callable[[], float] = time.monotonic
    started: float = field(init=False)

    def __post_init__(self) -> None:
        self.started = self.clock()

    def check(
        self,
        *,
        model_calls: int,
        spent: float,
        next_call_worst_case: float,
        tool_counts: dict[str, int],
    ) -> None:
        """Raise BudgetExceeded naming the first limit that the next model call would break."""
        # TODO 1: steps, then money (spent + worst case of the next call), time, per-tool
        raise NotImplementedError("TODO 1")
