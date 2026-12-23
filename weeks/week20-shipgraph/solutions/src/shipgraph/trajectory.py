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
    problems: list[str] = []
    steps = state.get("steps", [])
    tools = tool_names(steps)
    if spec.route is not None and state.get("route") != spec.route:
        problems.append(f"route was {state.get('route')!r}, expected {spec.route!r}")
    problems += [f"{t} was never called" for t in spec.required if t not in tools]
    problems += [f"{t} was called but is forbidden" for t in spec.forbidden if t in tools]
    position = 0
    for tool in spec.in_order:
        try:
            position = tools.index(tool, position) + 1
        except ValueError:
            problems.append(f"{tool} missing or out of order (expected order {spec.in_order})")
            break
    calls = sum(1 for s in steps if s["kind"] == "model")
    if spec.max_model_calls is not None and calls > spec.max_model_calls:
        problems.append(f"{calls} model calls, more than {spec.max_model_calls}")
    if spec.status is not None and state.get("status") != spec.status:
        problems.append(f"status was {state.get('status')!r}, expected {spec.status!r}")
    return problems
