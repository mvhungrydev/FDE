"""Evaluate how the agent got its answer, not only the answer.

A right answer reached by calling hold_shipment on a question, or after 11 searches,
is a failure you want CI to catch. A trajectory spec states what a good run looks like.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TrajectorySpec:
    route: str | None = None  # the route the router must choose
    required: list[str] = field(default_factory=list)  # tools that must be called
    forbidden: list[str] = field(default_factory=list)  # tools that must never be called
    in_order: list[str] = field(default_factory=list)  # these tools, in this order
    max_model_calls: int | None = None
    status: str | None = None  # e.g. "awaiting_approval", "done"


def tool_names(steps: list[dict[str, Any]]) -> list[str]:
    """Tool calls and human decisions, in order: both are actions in the trajectory."""
    return [s["name"] for s in steps if s["kind"] in ("tool", "human")]


def check(spec: TrajectorySpec, state: dict[str, Any]) -> list[str]:
    """Every way the run broke the spec, as readable sentences. Empty list = pass."""
    # TODO 8: route, required, forbidden, order (a subsequence), model calls, status
    raise NotImplementedError("TODO 8")
