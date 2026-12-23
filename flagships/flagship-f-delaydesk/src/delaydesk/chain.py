"""Delay chains: follow the aircraft back through its day to where the delay began."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from delaydesk.flights import Leg

PROPAGATES = 15  # minutes of inbound lateness left after the turn that count as a cause


@dataclass(frozen=True)
class Link:
    leg: Leg
    inherited: int  # minutes of lateness carried in from the previous leg (0 for the root)


def day_of(df: pd.DataFrame, tail: str, day: str) -> list[Leg]:
    rows = df[(df["TAIL_NUM"] == tail) & (df["FL_DATE"] == pd.Timestamp(day))]
    return [Leg.of(r) for _, r in rows.sort_values("CRS_DEP_MIN").iterrows()]


def trace(legs: list[Leg], flight: str) -> list[Link]:
    """The chain from the root leg to `flight`, using one aircraft's legs for one day.

    Inherited lateness = the previous leg's arrival delay minus the scheduled turn time
    (this leg's departure minus the previous leg's arrival). Follow the chain back while
    it is at least PROPAGATES minutes.
    """
    # TODO 1: find the flight; walk back leg by leg; stop at the first leg that did
    raise NotImplementedError("TODO 1")
