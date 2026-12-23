"""The rerouting optimiser: a minimum-cost multi-commodity flow, solved as an LP.

Every number the agent quotes comes from here. The model never does the arithmetic.
"""

from __future__ import annotations

from dataclasses import dataclass

from ortools.linear_solver import pywraplp  # noqa: F401 - used in TODO 2

from warroom.network import Disruption, Network


class Infeasible(RuntimeError):
    pass


@dataclass
class Plan:
    cost: float  # lanes plus unmet-demand penalties
    lane_cost: float
    flows: dict[tuple[int, str], float]  # (lane index, commodity) -> units
    production: dict[tuple[str, str], float]  # (plant, product) -> units
    unmet: dict[tuple[str, str], float]  # (customer, product) -> units short


def solve(net: Network, disruption: Disruption | None = None) -> Plan:
    disruption = disruption or Disruption()
    # TODO 2: a GLOP solver; variables, the five constraint families from Lesson 2,
    raise NotImplementedError("TODO 2")


@dataclass
class Delta:
    extra_cost: float
    extra_lane_cost: float
    newly_short: dict[tuple[str, str], float]  # (customer, product) -> extra units short
    lanes_started: list[int]  # used in the scenario, not the baseline
    lanes_stopped: list[int]


def compare(base: Plan, scenario: Plan) -> Delta:
    # TODO 3: differences, with lanes compared on whether they carry anything at all
    raise NotImplementedError("TODO 3")
