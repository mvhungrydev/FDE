"""Adoption metrics from the desk's decision log.

Each event is one JSON line: {"claim_ref", "received", "decided", "handler", "route",
"proposed", "approved", "outcome"}; times are ISO datetimes. A claim keyed in by hand
because extraction failed has route "keyed".
"""

from __future__ import annotations

import json
import statistics  # noqa: F401 - used in TODO 1
from collections import defaultdict  # noqa: F401 - used in TODOs 1 and 3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Event:
    claim_ref: str
    received: datetime
    decided: datetime
    handler: str
    route: str
    proposed: float
    approved: float
    outcome: str


def load(path: Path) -> list[Event]:
    events = []
    for line in path.read_text().splitlines():
        if line.strip():
            raw = json.loads(line)
            raw["received"] = datetime.fromisoformat(raw["received"])
            raw["decided"] = datetime.fromisoformat(raw["decided"])
            events.append(Event(**raw))
    return events


def week_of(moment: datetime) -> str:
    year, week, _ = moment.isocalendar()
    return f"{year}-W{week:02d}"


def weekly(events: list[Event], glass_claims: dict[str, int]) -> dict[str, dict[str, float]]:
    """Per ISO week (of the decision): active handlers, decisions, coverage, median hours.

    `glass_claims` is the claims system's count of all glass claims that week, so
    coverage is the share that went through the desk.
    """
    # TODO 1: group by week; coverage = decisions / glass claims; median hours from
    raise NotImplementedError("TODO 1")


def overridden(event: Event) -> bool:
    """The handler did not accept what the desk proposed."""
    # TODO 2: a paid amount different from the proposal, or a decline the desk did not
    raise NotImplementedError("TODO 2")


@dataclass(frozen=True)
class HandlerStats:
    handler: str
    decisions: int
    override_rate: float


def overrides(
    events: list[Event], flag_above: float = 0.3, minimum: int = 10
) -> tuple[list[HandlerStats], list[str]]:
    """Override rate per handler, and the handlers worth a conversation."""
    # TODO 3: stats sorted by handler; flag rates above flag_above with enough decisions
    raise NotImplementedError("TODO 3")


def improvement(baseline_hours: float, now_hours: float) -> float:
    """Share of time saved, e.g. 0.62 for 62% faster."""
    return round(1 - now_hours / baseline_hours, 3)
