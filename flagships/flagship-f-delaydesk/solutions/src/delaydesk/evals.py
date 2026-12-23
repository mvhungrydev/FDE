"""Compare the desk's explanation of each delay with the cause the airline reported."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from delaydesk.causes import Explanation
from delaydesk.chain import PROPAGATES


def agrees(e: Explanation, reported: str | None) -> bool:
    """Does the explanation agree with the flight's own reported cause?

    "late aircraft" agrees when the explanation says lateness was carried in; any other
    reported cause agrees when the explanation names it as the root cause and the flight
    did not inherit the delay. No reported cause (under 15 minutes) agrees with nothing.
    """
    if reported is None:
        return False
    if reported == "late aircraft":
        return e.inherited >= PROPAGATES
    return e.inherited < PROPAGATES and e.root_cause == reported


@dataclass
class Agreement:
    rate: float
    n: int
    confusion: Counter  # (reported, explained) -> count


def agreement(pairs: list[tuple[Explanation, str | None]]) -> Agreement:
    confusion: Counter = Counter()
    hits = 0
    for e, reported in pairs:
        explained = "late aircraft" if e.inherited >= PROPAGATES else e.root_cause
        confusion[(reported, explained)] += 1
        hits += agrees(e, reported)
    return Agreement(round(hits / len(pairs), 3) if pairs else 0.0, len(pairs), confusion)
