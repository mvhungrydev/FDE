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
    # not inherit enough lateness (that leg is the root); return root first
    index = next((i for i, leg in enumerate(legs) if leg.flight == flight), None)
    if index is None:
        raise KeyError(f"{flight} is not among these legs")
    chain: list[Link] = []
    i = index
    while True:
        inherited = 0
        if i > 0:
            turn = legs[i].dep_min - legs[i - 1].arr_min
            inherited = max(0, legs[i - 1].arr_delay - turn)
        if inherited < PROPAGATES:
            chain.append(Link(legs[i], 0))
            break
        chain.append(Link(legs[i], inherited))
        i -= 1
    return chain[::-1]
