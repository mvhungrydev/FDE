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
    reasons = []
    if canary.error_rate > baseline.error_rate + limits.max_error_increase:
        reasons.append(f"error rate {canary.error_rate:.2%} vs {baseline.error_rate:.2%}")
    if baseline.p95_seconds and canary.p95_seconds > baseline.p95_seconds * limits.max_p95_ratio:
        reasons.append(f"p95 {canary.p95_seconds:.1f}s vs {baseline.p95_seconds:.1f}s")
    if (
        baseline.cost_per_ticket
        and canary.cost_per_ticket > baseline.cost_per_ticket * limits.max_cost_ratio
    ):
        reasons.append(f"cost ${canary.cost_per_ticket:.4f} vs ${baseline.cost_per_ticket:.4f}")
    if (
        canary.accuracy is not None
        and baseline.accuracy is not None
        and canary.accuracy < baseline.accuracy - limits.max_accuracy_drop
    ):
        reasons.append(f"golden accuracy {canary.accuracy:.1%} vs {baseline.accuracy:.1%}")
    if reasons:
        return "rollback", reasons
    if canary.tickets < limits.min_tickets or canary.golden_runs < limits.min_golden:
        return "wait", [
            f"{canary.tickets}/{limits.min_tickets} tickets, "
            f"{canary.golden_runs}/{limits.min_golden} golden runs"
        ]
    return "promote", ["within every limit"]
