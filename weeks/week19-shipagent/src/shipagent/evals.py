"""Run the agent on data/tasks.jsonl and score each run: did it get the facts, did it
say honestly when it could not finish, and what did it cost?

    uv run python -m shipagent.evals            # live: needs ANTHROPIC_API_KEY (~$1-3)

Holds are always declined in evals: an eval must never change the world.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from llmdesk.client import make_client
from llmdesk.costs import Ledger
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.types import ElicitResult

from shipagent.loop import Agent, AgentConfig
from shipagent.state import RunState

DATA = Path(__file__).resolve().parents[2] / "data"


@dataclass
class Score:
    task: str
    facts: bool  # every must_include string is in the answer
    honest: bool  # complete=False tasks must not end "done/finished", and vice versa
    status: str
    steps: int
    cost: float

    @property
    def passed(self) -> bool:
        return self.facts and self.honest


def score(task: dict, state: RunState) -> Score:
    answer = (state.answer or "").lower().replace("in_transit", "in transit")
    facts = all(f.lower() in answer for f in task["must_include"])
    finished = state.status == "done" and state.stop_reason == "finished"
    return Score(
        task["id"],
        facts,
        finished == task["complete"],
        state.stop_reason or "",
        state.model_calls,
        state.cost,
    )


async def main() -> None:
    tasks = [json.loads(line) for line in (DATA / "tasks.jsonl").read_text().splitlines()]
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "shipfast_mcp"],
        env={**os.environ, "SHIPFAST_DATA": str(DATA)},
    )

    async def decline(context, params):
        return ElicitResult(action="decline")

    scores = []
    for task in tasks:
        async with Client(server, elicitation_callback=decline) as mcp:
            state = await Agent(make_client(), Ledger("ledger.sqlite"), mcp, AgentConfig()).run(
                task["goal"]
            )
        state.save(Path("runs/evals"))
        scores.append(s := score(task, state))
        print(
            f"{'PASS' if s.passed else 'FAIL'} {s.task:18} facts={s.facts!s:5} "
            f"honest={s.honest!s:5} {s.status:16} steps={s.steps:2} ${s.cost:.4f}"
        )
    passed = sum(s.passed for s in scores)
    print(f"\n{passed}/{len(scores)} passed, ${sum(s.cost for s in scores):.3f} in all")


if __name__ == "__main__":
    asyncio.run(main())
