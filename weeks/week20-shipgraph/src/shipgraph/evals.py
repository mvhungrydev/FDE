"""Live trajectory evals: run each task, check the answer AND the path it took.

    uv run python -m shipgraph.evals          # needs ANTHROPIC_API_KEY

Every approval in an eval is declined, by "eval-bot": evals never change anything.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from llmdesk.client import make_client
from llmdesk.costs import Ledger
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from shipgraph.graph import Deps, approval_callback, build_graph
from shipgraph.trajectory import TrajectorySpec, check

DATA = Path(__file__).resolve().parents[2] / "data"


def answer_problems(task: dict, state: dict) -> list[str]:
    answer = (state.get("answer") or "").lower().replace("in_transit", "in transit")
    problems = [
        f"answer lacks {s!r}" for s in task.get("must_include", []) if s.lower() not in answer
    ]
    problems += [
        f"answer contains {s!r}" for s in task.get("must_not_include", []) if s.lower() in answer
    ]
    return problems


async def main() -> None:
    tasks = [json.loads(x) for x in (DATA / "trajectory_tasks.jsonl").read_text().splitlines()]
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "shipfast_mcp"],
        env={**os.environ, "SHIPFAST_DATA": str(DATA)},
    )
    passed = 0
    for task in tasks:
        approvals: dict[str, bool] = {}
        async with Client(server, elicitation_callback=approval_callback(approvals)) as mcp:
            graph = build_graph(
                Deps(make_client(), Ledger("ledger.sqlite"), mcp, approvals), InMemorySaver()
            )
            config = {"configurable": {"thread_id": task["id"]}}
            state = await graph.ainvoke(
                {"request": task["request"], "steps": [], "flags": []}, config
            )
            if state.get("__interrupt__"):
                state = await graph.ainvoke(
                    Command(resume={"approved": False, "by": "eval-bot"}), config
                )
        problems = check(TrajectorySpec(**task["spec"]), state) + answer_problems(task, state)
        cost = sum(s.get("cost", 0) for s in state["steps"])
        passed += not problems
        print(
            f"{'PASS' if not problems else 'FAIL'} {task['id']:22} ${cost:.4f} "
            f"{'; '.join(problems)}"
        )
    print(f"\n{passed}/{len(tasks)} passed")


if __name__ == "__main__":
    asyncio.run(main())
