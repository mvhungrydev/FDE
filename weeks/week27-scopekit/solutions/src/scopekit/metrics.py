"""Success metrics the customer will sign.

A metric is only useful if everyone can tell, on a given day, whether it was met:
it needs a baseline measured today, a target, a direction, a way to measure it, a
date, and an owner on the customer's side.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Metric:
    name: str
    unit: str
    baseline: float | None
    target: float
    direction: str  # "down" (lower is better) or "up"
    measured_by: str  # how, concretely: a query, a sample, a report
    owner: str  # a named person at the customer
    by: date
    kind: str = "outcome"  # outcome | guardrail


def check(metric: Metric, today: date) -> list[str]:
    problems = []
    if metric.direction not in ("up", "down"):
        problems.append("direction must be up or down")
    if metric.baseline is None:
        problems.append("no baseline: measure today's value before promising a change")
    elif metric.kind == "outcome":
        better = (
            metric.target < metric.baseline
            if metric.direction == "down"
            else metric.target > metric.baseline
        )
        if not better:
            problems.append("target is not better than the baseline")
    elif metric.kind == "guardrail":
        worse = (
            metric.target > metric.baseline
            if metric.direction == "down"
            else metric.target < metric.baseline
        )
        if worse:
            problems.append("a guardrail target must not be worse than the baseline")
    if len(metric.measured_by.split()) < 4:
        problems.append("say concretely how it is measured")
    if not metric.owner.strip():
        problems.append("no owner at the customer")
    if metric.by <= today:
        problems.append("the date has passed")
    return [f"{metric.name}: {p}" for p in problems]


def check_set(metrics: list[Metric], today: date) -> list[str]:
    problems = [p for m in metrics for p in check(m, today)]
    outcomes = [m for m in metrics if m.kind == "outcome"]
    if not 1 <= len(outcomes) <= 3:
        problems.append(f"{len(outcomes)} outcome metrics; pick one to three")
    if not any(m.kind == "guardrail" for m in metrics):
        problems.append("no guardrail: what must not get worse?")
    return problems


def met(metric: Metric, value: float) -> bool:
    return value <= metric.target if metric.direction == "down" else value >= metric.target
