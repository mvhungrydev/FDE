"""Reported causes, and the explanation the agent gives for a delay."""

from __future__ import annotations

from dataclasses import dataclass

from delaydesk.chain import Link

LABELS = {
    "CARRIER_DELAY": "carrier",
    "WEATHER_DELAY": "weather",
    "NAS_DELAY": "air traffic",
    "SECURITY_DELAY": "security",
    "LATE_AIRCRAFT_DELAY": "late aircraft",
}


def reported_cause(causes: dict[str, float]) -> str | None:
    """The cause with the most minutes; None if no cause was reported (under 15 late)."""
    # LABELS; None when there are no causes or all are zero
    if not causes or max(causes.values()) <= 0:
        return None
    best = max(LABELS, key=lambda c: (causes.get(c, 0), -list(LABELS).index(c)))
    return LABELS[best]


@dataclass(frozen=True)
class Explanation:
    flight: str
    arr_delay: int
    chain: list[str]  # flights from the root to this one
    root_cause: str | None  # the root leg's own reported cause, never "late aircraft"
    inherited: int  # minutes this flight carried in


def explain(chain: list[Link]) -> Explanation:
    root, last = chain[0], chain[-1]
    own = {k: v for k, v in root.leg.causes.items() if k != "LATE_AIRCRAFT_DELAY"}
    return Explanation(
        last.leg.flight,
        last.leg.arr_delay,
        [x.leg.flight for x in chain],
        reported_cause(own),
        last.inherited,
    )
