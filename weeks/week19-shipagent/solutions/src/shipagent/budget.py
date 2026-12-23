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
        if model_calls >= self.max_model_calls:
            raise BudgetExceeded("max_model_calls", f"{model_calls} of {self.max_model_calls}")
        if spent + next_call_worst_case > self.max_cost:
            raise BudgetExceeded(
                "max_cost",
                f"${spent:.4f} spent, next call could add "
                f"${next_call_worst_case:.4f}, limit ${self.max_cost:.2f}",
            )
        elapsed = self.clock() - self.started
        if elapsed > self.max_seconds:
            raise BudgetExceeded("max_seconds", f"{elapsed:.0f}s of {self.max_seconds:.0f}s")
        for tool, count in sorted(tool_counts.items()):
            if count > self.max_calls_per_tool:
                raise BudgetExceeded(
                    "max_calls_per_tool",
                    f"{tool} called {count} times (limit {self.max_calls_per_tool})",
                )
