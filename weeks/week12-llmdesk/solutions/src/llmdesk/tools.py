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
    messages = list(request.pop("messages"))
    run = ToolRun(text="", turns=0, cost=0.0, messages=messages)
    for _ in range(max_turns):
        reply = complete(
            client, ledger, purpose=purpose, messages=messages, tools=tool_specs, **request
        )
        run.turns += 1
        run.cost += reply.cost
        message = reply.message
        if message.stop_reason != "tool_use":
            run.text = reply.text
            return run
        # Send the assistant turn back UNCHANGED: thinking blocks (with their signatures)
        # must go back exactly as they came, or the next request is refused.
        messages.append({"role": "assistant", "content": message.content})
        results = []
        for block in message.content:
            if block.type != "tool_use":
                continue
            run.tool_calls.append((block.name, dict(block.input)))
            result: dict[str, Any] = {"type": "tool_result", "tool_use_id": block.id}
            try:
                if block.name not in tools:
                    raise ToolError(f"unknown tool {block.name}")
                result["content"] = json.dumps(tools[block.name](**block.input))
            except ToolError as exc:
                result.update(content=str(exc), is_error=True)
            except Exception:  # noqa: BLE001 - never leak internals to the model
                result.update(content="internal error; try something else", is_error=True)
            results.append(result)
        messages.append({"role": "user", "content": results})
    raise ToolLoopLimit(f"no final answer after {max_turns} turns")
