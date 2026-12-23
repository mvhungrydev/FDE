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
    first: dict[str, datetime] = {}
    for e in sorted(events, key=lambda e: e.at):
        if e.kind not in ORDER:
            raise ValueError(f"unknown event {e.kind!r}")
        first.setdefault(e.kind, e.at)
    if "fault_injected" not in first:
        raise ValueError("a drill starts with fault_injected")

    def minutes(a: str, b: str) -> float | None:
        if a not in first or b not in first:
            return None
        return round((first[b] - first[a]).total_seconds() / 60, 1)

    return {
        "detect": minutes("fault_injected", "alert_fired"),
        "acknowledge": minutes("alert_fired", "acknowledged"),
        "mitigate": minutes("fault_injected", "mitigated"),
    }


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
    # and the empty sections a team fills in together
    times = measure(events)
    misses = grade(times, targets)
    lines = [
        f"# Postmortem: {title}",
        "",
        "| Time to detect | Time to acknowledge | Time to mitigate |",
        "|---|---|---|",
        "| "
        + " | ".join(
            "—" if times[k] is None else f"{times[k]} min"
            for k in ("detect", "acknowledge", "mitigate")
        )
        + " |",
        "",
        "**Targets:** " + ("; ".join(misses) if misses else "all targets met"),
        "",
        "## Timeline",
        "",
    ]
    lines += [
        f"- {e.at:%H:%M} {e.kind.replace('_', ' ')}{': ' + e.note if e.note else ''}"
        for e in sorted(events, key=lambda e: e.at)
    ]
    lines += [
        "",
        "## What happened",
        "",
        "## What went well",
        "",
        "## What was hard",
        "",
        "## Actions (owner, date)",
        "",
    ]
    return "\n".join(lines)
