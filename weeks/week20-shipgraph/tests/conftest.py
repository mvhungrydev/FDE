import json
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from llmdesk.costs import Ledger
from mcp import Client
from shipfast_mcp.server import build_server
from shipfast_mcp.store import Store

from shipgraph.graph import Deps, approval_callback, build_graph
from tests.fakeapi import FakeClaude, message, text, tool_use

DATA = Path(__file__).resolve().parents[1] / "data"
FAST, SMART = "claude-haiku-5-5", "claude-sonnet-5-5"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store() -> Store:
    return Store.load(DATA)


@pytest.fixture
async def world(store):
    """The real MCP server in-process, with the approval-backed confirmation callback."""
    approvals: dict[str, bool] = {}
    async with Client(
        build_server(store), elicitation_callback=approval_callback(approvals)
    ) as mcp:
        yield mcp, approvals


def route(r, sid=None, reason=None):
    return message(
        [text(json.dumps({"route": r, "shipment_id": sid, "reason": reason}))], model=FAST
    )


def call(name, inp, id_="toolu_1", model=SMART):
    return message([tool_use(name, inp, id_)], stop="tool_use", model=model)


def finish(answer, id_="toolu_f"):
    return call("finish", {"answer": answer}, id_)


def say(words, model=SMART):
    return message([text(words)], model=model)


def make(world, *replies, checkpointer=None, **deps):
    mcp, approvals = world
    fake = FakeClaude(*replies)
    d = Deps(
        fake.client(max_retries=0),
        Ledger(daily_budget=100),
        mcp,
        approvals,
        fast_model=FAST,
        smart_model=SMART,
        **deps,
    )
    return build_graph(d, checkpointer or InMemorySaver()), fake


def thread(name="t1"):
    return {"configurable": {"thread_id": name}}
