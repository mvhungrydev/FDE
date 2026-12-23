"""Evaluate the desk on a labelled golden set, and gate releases on the result.

The golden set is JSON lines: {"ref", "email", "fields": {...}, "route"}. Labels come
from handlers, never from the model being tested.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from claimdesk.claims_api import ClaimsAPI
from claimdesk.desk import Case, Desk
from claimdesk.extract import Model
from claimdesk.models import Claim
from claimdesk.policy import PolicyStore

SCORED = ("policy_id", "loss_date", "amount", "document", "vin")


@dataclass(frozen=True)
class Golden:
    ref: str
    email: str
    fields: dict[str, Any]
    route: str


def load(path: Path) -> list[Golden]:
    return [Golden(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]


def run(
    golden: list[Golden], model: Model, policies: PolicyStore, claims: ClaimsAPI
) -> dict[str, Case]:
    desk = Desk(model, policies, claims)
    return {g.ref: desk.receive(g.ref, g.email) for g in golden}


def same(name: str, got: Any, want: Any) -> bool:
    if name == "amount":
        return got is not None and want is not None and abs(got - want) < 0.005
    if isinstance(got, date):
        got = got.isoformat()
    if name == "policy_id" and got is not None:
        got = got.upper()
    return got == want


@dataclass
class FieldReport:
    accuracy: dict[str, float]
    exact: float  # share of cases with every scored field right
    failures: int  # extractions that raised
    wrong: dict[str, list[str]] = field(default_factory=dict)  # field -> refs


def score_fields(claims: dict[str, Claim | None], golden: list[Golden]) -> FieldReport:
    right = Counter()
    wrong: dict[str, list[str]] = {name: [] for name in SCORED}
    exact = failures = 0
    for g in golden:
        claim = claims.get(g.ref)
        if claim is None:
            failures += 1
        all_right = True
        for name in SCORED:
            got = getattr(claim, name) if claim else None
            if claim is not None and same(name, got, g.fields.get(name)):
                right[name] += 1
            else:
                wrong[name].append(g.ref)
                all_right = False
        exact += all_right
    n = len(golden)
    return FieldReport(
        {name: right[name] / n for name in SCORED},
        exact / n,
        failures,
        {k: v for k, v in wrong.items() if v},
    )


@dataclass
class RouteReport:
    accuracy: float
    confusion: Counter  # (expected, predicted) -> count
    errors: list[tuple[str, str, str, str]]  # (ref, expected, predicted, severity)

    @property
    def critical(self) -> int:
        return sum(1 for e in self.errors if e[3] == "critical")


def severity(expected: str, predicted: str) -> str | None:
    """critical: money moves on one click, or fraud is missed. minor: a person still looks."""
    if expected == predicted:
        return None
    if predicted == "fast_track" or expected == "siu":
        return "critical"
    return "minor"


def score_routes(cases: dict[str, Case], golden: list[Golden]) -> RouteReport:
    confusion: Counter = Counter()
    errors = []
    for g in golden:
        predicted = cases[g.ref].route
        confusion[(g.route, predicted)] += 1
        level = severity(g.route, predicted)
        if level:
            errors.append((g.ref, g.route, predicted, level))
    return RouteReport(1 - len(errors) / len(golden), confusion, errors)


@dataclass(frozen=True)
class Thresholds:
    field_minimum: dict[str, float]
    route_accuracy: float = 0.9
    max_failure_rate: float = 0.05


def gate(fields: FieldReport, routes: RouteReport, limits: Thresholds, n: int) -> list[str]:
    """Why this build may not be released. Empty means it may."""
    problems = []
    if routes.critical:
        problems.append(f"{routes.critical} critical routing errors (must be 0)")
    if routes.accuracy < limits.route_accuracy:
        problems.append(f"route accuracy {routes.accuracy:.0%} below {limits.route_accuracy:.0%}")
    if fields.failures / n > limits.max_failure_rate:
        problems.append(
            f"extraction failed on {fields.failures} of {n} (limit {limits.max_failure_rate:.0%})"
        )
    for name, minimum in limits.field_minimum.items():
        if fields.accuracy[name] < minimum:
            problems.append(f"{name} accuracy {fields.accuracy[name]:.0%} below {minimum:.0%}")
    return problems
