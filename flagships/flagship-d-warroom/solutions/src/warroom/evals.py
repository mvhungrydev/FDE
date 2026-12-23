"""Score the agent against scenarios the optimiser has already solved."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from warroom.tools import ungrounded  # noqa: F401 - used in TODO 5


@dataclass(frozen=True)
class Scenario:
    name: str
    question: str
    closed: list[str]
    weekly_cost: float
    units_short: dict[str, float]


def load(path: Path) -> list[Scenario]:
    return [Scenario(**s) for s in yaml.safe_load(path.read_text())["scenarios"]]


def check(s: Scenario, reported: dict[str, Any], answer: str, tool_outputs: list[Any]) -> list[str]:
    """`reported` is what the agent said the plan was: weekly_cost and units_short."""
    # products short, each within 0.01 units; then every ungrounded number in the answer
    problems = []
    cost = reported.get("weekly_cost")
    if cost is None or abs(cost - s.weekly_cost) > 0.005 * max(abs(s.weekly_cost), 1):
        problems.append(f"weekly cost {cost} is not the proved {s.weekly_cost}")
    got = reported.get("units_short", {})
    if set(got) != set(s.units_short):
        problems.append(f"short {sorted(got)} but the plan has {sorted(s.units_short)}")
    else:
        problems += [
            f"{k}: {got[k]} short, plan has {v}"
            for k, v in s.units_short.items()
            if abs(got[k] - v) > 0.01
        ]
    problems += [
        f"number {n:g} is not from any tool" for n in ungrounded(answer, tool_outputs, s.question)
    ]
    return problems
