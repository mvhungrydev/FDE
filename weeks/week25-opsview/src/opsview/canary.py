"""Release a new P3 version to a slice of traffic, compare it with the current one, and
promote it, wait, or roll back, by rule rather than by mood.

For an LLM system the comparison includes quality and cost, not only errors and latency:
a prompt change can keep every request "successful" while doubling cost or getting
actions wrong. So the canary also triages a sample of golden-set tickets (shadow runs).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Stats:
    tickets: int
    errors: int
    p95_seconds: float
    cost_per_ticket: float
    golden_runs: int = 0
    golden_correct: int = 0

    @property
    def error_rate(self) -> float:
        return self.errors / self.tickets if self.tickets else 0.0

    @property
    def accuracy(self) -> float | None:
        return self.golden_correct / self.golden_runs if self.golden_runs else None


@dataclass(frozen=True)
class Limits:
    min_tickets: int = 200
    min_golden: int = 50
    max_error_increase: float = 0.005  # absolute: +0.5 percentage points
    max_p95_ratio: float = 1.25
    max_cost_ratio: float = 1.20
    max_accuracy_drop: float = 0.02


def decide(baseline: Stats, canary: Stats, limits: Limits = Limits()) -> tuple[str, list[str]]:
    """("rollback" | "wait" | "promote", reasons)."""
    # TODO 6: any breach -> rollback (even early); too little data -> wait; else promote
    raise NotImplementedError("TODO 6")
