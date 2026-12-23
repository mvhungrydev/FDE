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
    # TODO 1: per-field accuracy; a failed extraction is wrong on every field
    raise NotImplementedError("TODO 1")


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
    # TODO 2: None when right; critical for a wrong fast track or a missed SIU
    raise NotImplementedError("TODO 2")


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
    # TODO 3: critical route errors, route accuracy, failure rate, each field minimum
    raise NotImplementedError("TODO 3")
