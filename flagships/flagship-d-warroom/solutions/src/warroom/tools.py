"""The agent's tools, and the check that every number it says came from a tool."""

from __future__ import annotations

import re
from typing import Any

from warroom.network import Disruption, Network, cut_off
from warroom.optimise import Infeasible, compare, solve

TOOLS = [
    {
        "name": "run_scenario",
        "description": "Solve the best plan with some ports or sites closed and some lanes at "
        "reduced capacity, and compare it with normal operations.",
        "input_schema": {
            "type": "object",
            "properties": {
                "closed": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "port codes (LGB, OAK, SAV) or site ids",
                },
                "capacity_factor": {
                    "type": "object",
                    "additionalProperties": {"type": "number"},
                    "description": "lane index -> fraction of normal capacity",
                },
            },
            "required": ["closed"],
        },
    },
]


def run_scenario(
    net: Network, closed: list[str], capacity_factor: dict[str, float] | None = None
) -> dict[str, Any]:
    known = (
        {ln.via for ln in net.lanes if ln.via}
        | set(net.suppliers)
        | set(net.plants)
        | set(net.dcs)
        | set(net.customers)
    )
    unknown = sorted(set(closed) - known)
    if unknown:
        return {"error": f"unknown ports or sites: {unknown}"}
    disruption = Disruption(
        frozenset(closed), {int(k): float(v) for k, v in (capacity_factor or {}).items()}
    )
    try:
        base, plan = solve(net), solve(net, disruption)
    except Infeasible as error:
        return {"error": str(error)}
    delta = compare(base, plan)
    return {
        "weekly_cost": plan.cost,
        "baseline_weekly_cost": base.cost,
        "extra_weekly_cost": delta.extra_cost,
        "units_short": {f"{c} {p}": q for (c, p), q in plan.unmet.items()},
        "cut_off": cut_off(net, disruption),
        "lanes_started": delta.lanes_started,
        "lanes_stopped": delta.lanes_stopped,
    }


NUMBER = re.compile(r"(?<![\w.])-?\$?\d[\d,]*(?:\.\d+)?%?")


def numbers_in(text: str) -> list[float]:
    """Every number written in the text: '$84,680', '250', '3.5%'."""
    return [
        float(m.group().replace("$", "").replace(",", "").rstrip("%"))
        for m in NUMBER.finditer(text)
    ]


def ungrounded(answer: str, tool_outputs: list[Any], question: str = "") -> list[float]:
    """Numbers in the answer that appear neither in any tool output nor in the question."""
    # keys included) and the question; a number is grounded if it matches one to 0.01
    seen: set[float] = set(numbers_in(question))

    def walk(value: Any) -> None:
        if isinstance(value, bool):
            return
        if isinstance(value, int | float):
            seen.add(float(value))
        elif isinstance(value, str):
            seen.update(numbers_in(value))
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(k)
                walk(v)
        elif isinstance(value, list | tuple | set | frozenset):
            for v in value:
                walk(v)

    for output in tool_outputs:
        walk(output)
    return [n for n in numbers_in(answer) if not any(abs(n - s) < 0.01 for s in seen)]
