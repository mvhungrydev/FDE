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
    # the objective; solve; raise Infeasible unless OPTIMAL; round to 2 places, drop zeros
    s = pywraplp.Solver.CreateSolver("GLOP")
    inf = s.infinity()
    flow = {
        (lane.index, c): s.NumVar(0, inf, f"f{lane.index}_{c}")
        for lane in net.lanes
        for c in net.commodities(lane)
    }
    make = {
        (p, prod): s.NumVar(0, cap, f"m_{p}_{prod}")
        for p, plant in net.plants.items()
        for prod, cap in plant["makes"].items()
    }
    short = {
        (cu, prod): s.NumVar(0, qty, f"u_{cu}_{prod}")
        for cu, c in net.customers.items()
        for prod, qty in c["demand"].items()
    }

    def into(node: str, c: str):
        return sum(
            flow[(ln.index, c)] for ln in net.lanes if ln.dest == node and (ln.index, c) in flow
        )

    def out_of(node: str, c: str):
        return sum(
            flow[(ln.index, c)] for ln in net.lanes if ln.origin == node and (ln.index, c) in flow
        )

    for lane in net.lanes:  # lane capacity
        s.Add(
            sum(flow[(lane.index, c)] for c in net.commodities(lane)) <= disruption.capacity(lane)
        )
    for sup, x in net.suppliers.items():  # supplier limits
        for comp, qty in x["supplies"].items():
            s.Add(out_of(sup, comp) <= qty)
    components = {c for p in net.products.values() for c in p["bom"]}
    for p, plant in net.plants.items():  # plants: components in, products out
        for comp in components:
            s.Add(
                into(p, comp)
                >= sum(
                    make[(p, prod)] * net.products[prod]["bom"].get(comp, 0)
                    for prod in plant["makes"]
                )
            )
        for prod in net.products:
            made = make.get((p, prod), 0)
            s.Add(out_of(p, prod) == made)
    for dc in net.dcs:  # DCs pass goods through
        for prod in net.products:
            s.Add(into(dc, prod) == out_of(dc, prod))
    for cu, c in net.customers.items():  # demand met or short
        for prod, qty in c["demand"].items():
            s.Add(into(cu, prod) + short[(cu, prod)] == qty)
    lane_cost = sum(flow[(ln.index, c)] * ln.cost for ln in net.lanes for c in net.commodities(ln))
    penalty = sum(short[k] * net.customers[k[0]]["penalty"] for k in short)
    s.Minimize(lane_cost + penalty)
    if s.Solve() != pywraplp.Solver.OPTIMAL:
        raise Infeasible("no optimal plan")

    def kept(variables):
        return {
            k: round(v.solution_value(), 2)
            for k, v in variables.items()
            if round(v.solution_value(), 2) > 0
        }

    flows = kept(flow)
    lanes = {ln.index: ln for ln in net.lanes}
    total_lane = round(sum(q * lanes[i].cost for (i, _), q in flows.items()), 2)
    unmet = kept(short)
    total = round(
        total_lane + sum(q * net.customers[cu]["penalty"] for (cu, _), q in unmet.items()), 2
    )
    return Plan(total, total_lane, flows, kept(make), unmet)


@dataclass
class Delta:
    extra_cost: float
    extra_lane_cost: float
    newly_short: dict[tuple[str, str], float]  # (customer, product) -> extra units short
    lanes_started: list[int]  # used in the scenario, not the baseline
    lanes_stopped: list[int]


def compare(base: Plan, scenario: Plan) -> Delta:
    newly = {
        k: round(v - base.unmet.get(k, 0), 2)
        for k, v in scenario.unmet.items()
        if round(v - base.unmet.get(k, 0), 2) > 0
    }
    used_base = {i for i, _ in base.flows}
    used_new = {i for i, _ in scenario.flows}
    return Delta(
        round(scenario.cost - base.cost, 2),
        round(scenario.lane_cost - base.lane_cost, 2),
        newly,
        sorted(used_new - used_base),
        sorted(used_base - used_new),
    )
