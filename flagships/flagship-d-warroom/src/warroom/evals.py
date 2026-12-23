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
    # TODO 5: cost within 0.5% of the proved one; exactly the same customers and
    raise NotImplementedError("TODO 5")
