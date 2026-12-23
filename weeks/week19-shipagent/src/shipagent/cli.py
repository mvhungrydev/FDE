"""Run the agent from a terminal against the stdio shipfast-mcp server.

uv run shipagent "Which of CRM-00579's shipments are in exception?"
uv run shipagent --max-cost 0.10 --save runs/ "..."
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from llmdesk.client import make_client
from llmdesk.costs import Ledger
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.types import ElicitResult

from shipagent.budget import Budget
from shipagent.loop import Agent, AgentConfig

DATA = Path(__file__).resolve().parents[2] / "data"


async def ask_person(context, params) -> ElicitResult:
    """The server wants a person to confirm something. Ask in the terminal."""
    print(f"\n*** {params.message}")
    yes = await asyncio.to_thread(input, "Confirm? [y/N] ")
    if yes.strip().lower() == "y":
        return ElicitResult(action="accept", content={"confirm": True})
    return ElicitResult(action="decline")


def main() -> None:
    parser = argparse.ArgumentParser(description="ShipFast's ops agent, from scratch")
    parser.add_argument("goal")
    parser.add_argument("--max-cost", type=float, default=0.25)
    parser.add_argument("--max-steps", type=int, default=12)
    parser.add_argument("--save", type=Path, default=Path("runs"))
    args = parser.parse_args()

    async def run() -> None:
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "shipfast_mcp"],
            env={**os.environ, "SHIPFAST_DATA": str(DATA)},
        )
        config = AgentConfig(
            budget=lambda: Budget(max_model_calls=args.max_steps, max_cost=args.max_cost)
        )
        async with Client(server, elicitation_callback=ask_person) as mcp:
            state = await Agent(make_client(), Ledger("ledger.sqlite"), mcp, config).run(args.goal)
        for step in state.steps:
            mark = "!" if step.is_error else " "
            print(f"{mark} {step.kind:5} {step.name:16} {str(step.input)[:60]}")
        print(
            f"\n{state.status} ({state.stop_reason}), {state.model_calls} model calls, "
            f"${state.cost:.4f}\n\n{state.answer or ''}"
        )
        print(f"\nsaved {state.save(args.save)}")

    asyncio.run(run())
