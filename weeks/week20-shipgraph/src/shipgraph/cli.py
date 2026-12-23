"""Run the graph from a terminal. Runs are checkpointed in runs.sqlite, so a run paused
for approval can be finished later, even after a restart.

    uv run shipgraph "Where is SH-0007147?"
    uv run shipgraph "Hold SH-0007147, the dock address is wrong"      # pauses for approval
    uv run shipgraph --resume <thread-id> --as dana                    # decide later
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import uuid
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from llmdesk.client import make_client
from llmdesk.costs import Ledger
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from shipgraph.graph import Deps, approval_callback, build_graph

DATA = Path(__file__).resolve().parents[2] / "data"


def show(state: dict) -> None:
    for step in state.get("steps", []):
        print(f"  {step['kind']:5} {step['name']:32} {str(step.get('input', ''))[:50]}")
    if state.get("flags"):
        print(f"  flags: {state['flags']}")


async def main_async(args: argparse.Namespace) -> None:
    approvals: dict[str, bool] = {}
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "shipfast_mcp"],
        env={**os.environ, "SHIPFAST_DATA": str(DATA)},
    )
    async with (
        Client(server, elicitation_callback=approval_callback(approvals)) as mcp,
        AsyncSqliteSaver.from_conn_string("runs.sqlite") as saver,
    ):
        deps = Deps(make_client(), Ledger("ledger.sqlite"), mcp, approvals)
        graph = build_graph(deps, saver)
        thread_id = args.resume or uuid.uuid4().hex[:10]
        config = {"configurable": {"thread_id": thread_id}}
        if args.resume:
            pending = (await graph.aget_state(config)).interrupts
            if not pending:
                print(f"thread {thread_id} is not waiting for anyone")
                return
            print(f"Waiting for approval: {pending[0].value}")
            yes = input(f"Approve as {args.as_}? [y/N] ").strip().lower() == "y"
            state = await graph.ainvoke(Command(resume={"approved": yes, "by": args.as_}), config)
        else:
            state = await graph.ainvoke({"request": args.request, "steps": [], "flags": []}, config)
        show(state)
        if state.get("__interrupt__"):
            print(
                f"\nPaused for approval: {state['__interrupt__'][0].value['summary']}\n"
                f"Decide with: shipgraph --resume {thread_id} --as <your name>"
            )
        else:
            print(f"\n{state.get('status')}: {state.get('answer')}")


def main() -> None:
    parser = argparse.ArgumentParser(description="ShipFast's ops agent on LangGraph")
    parser.add_argument("request", nargs="?")
    parser.add_argument("--resume", metavar="THREAD")
    parser.add_argument("--as", dest="as_", default=os.environ.get("USER", "unknown"))
    args = parser.parse_args()
    if not (args.request or args.resume):
        parser.error("give a request, or --resume THREAD")
    asyncio.run(main_async(args))
