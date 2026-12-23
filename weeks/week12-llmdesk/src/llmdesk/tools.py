"""Tool use: the model asks for a function call, we run it, we send back the result.

The loop is the heart of every agent you'll build in Weeks 19 and 20. Here it's
deliberately small: one tool, a turn limit, and errors returned to the model
instead of crashing.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import anthropic

from llmdesk.client import complete  # noqa: F401 - used in TODO 5
from llmdesk.costs import Ledger

GET_SHIPMENT = {
    "name": "get_shipment",
    "description": (
        "Look up one ShipFast shipment by its id. Returns its status (in_transit, "
        "delivered, exception, cancelled), last known location, promised date, carrier, "
        "and delivery date if delivered. Use it whenever a ticket mentions a shipment id."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "shipment_id": {"type": "string", "description": "e.g. SH-0007147"},
        },
        "required": ["shipment_id"],
    },
}


class ToolError(Exception):
    """A problem the model should hear about and can work around."""


class ToolLoopLimit(RuntimeError):
    pass


class ShipmentLookup:
    def __init__(self, path: str | Path) -> None:
        self.shipments: dict[str, dict] = json.loads(Path(path).read_text())
        self.calls: list[str] = []

    def __call__(self, shipment_id: str) -> dict[str, Any]:
        self.calls.append(shipment_id)
        shipment_id = shipment_id.strip().upper()
        if not re.fullmatch(r"SH-\d{7}", shipment_id):
            raise ToolError(f"{shipment_id!r} is not a shipment id (SH- and 7 digits)")
        if shipment_id not in self.shipments:
            raise ToolError(f"no shipment {shipment_id}")
        return {"shipment_id": shipment_id, **self.shipments[shipment_id]}


@dataclass
class ToolRun:
    text: str
    turns: int
    cost: float
    messages: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[tuple[str, dict]] = field(default_factory=list)


def run_tool_loop(
    client: anthropic.Anthropic,
    ledger: Ledger,
    *,
    tools: dict[str, Callable[..., Any]],
    tool_specs: list[dict[str, Any]],
    purpose: str,
    max_turns: int = 5,
    **request: Any,
) -> ToolRun:
    # TODO 5: call; if the model wants tools, run them, send results back; repeat
    raise NotImplementedError("TODO 5")
