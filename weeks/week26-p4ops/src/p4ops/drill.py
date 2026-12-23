"""Incident drills: break something on purpose, then measure how the team and the tooling
did. The numbers that matter are time to detect (fault to alert), time to acknowledge
(alert to a person on it) and time to mitigate (fault to users no longer affected).

A drill's timeline is a list of events with timestamps:

    fault_injected, alert_fired, acknowledged, mitigated, resolved
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

ORDER = ("fault_injected", "alert_fired", "acknowledged", "mitigated", "resolved")


@dataclass(frozen=True)
class Event:
    kind: str
    at: datetime
    note: str = ""


@dataclass(frozen=True)
class Targets:
    detect_min: float = 5
    acknowledge_min: float = 10
    mitigate_min: float = 30


def measure(events: list[Event]) -> dict[str, float | None]:
    """Minutes for detect, acknowledge and mitigate. None when a step never happened."""
    # TODO 4: first time of each kind; minutes between the right pairs; check order
    raise NotImplementedError("TODO 4")


def grade(times: dict[str, float | None], targets: Targets = Targets()) -> list[str]:
    """Each target missed, in words. A step that never happened always misses."""
    misses = []
    for name, limit in (
        ("detect", targets.detect_min),
        ("acknowledge", targets.acknowledge_min),
        ("mitigate", targets.mitigate_min),
    ):
        value = times[name]
        if value is None:
            misses.append(f"{name}: never happened")
        elif value > limit:
            misses.append(f"{name}: {value} min (target {limit})")
    return misses


def postmortem(title: str, events: list[Event], targets: Targets = Targets()) -> str:
    """A blameless postmortem skeleton, with the timeline and numbers filled in."""
    # TODO 5: title, the three times, misses (or "all targets met"), the timeline,
    raise NotImplementedError("TODO 5")
