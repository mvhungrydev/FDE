from pathlib import Path

import pytest
from llmdesk.costs import Ledger
from mcp import Client
from mcp.types import ElicitResult
from shipfast_mcp.server import build_server
from shipfast_mcp.store import Store

from shipagent.budget import Budget
from shipagent.loop import Agent, AgentConfig
from tests.fakeapi import FakeClaude

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store() -> Store:
    return Store.load(DATA)


@pytest.fixture
async def mcp(store):
    async def decline(context, params):
        return ElicitResult(action="decline")

    async with Client(build_server(store), elicitation_callback=decline) as client:
        yield client


def make_agent(mcp, *replies, budget: Budget | None = None, **config) -> tuple[Agent, FakeClaude]:
    """An agent whose 'Claude' answers with the scripted replies, in order."""
    fake = FakeClaude(*replies)
    cfg = AgentConfig(model="claude-sonnet-5-5", **config)
    if budget is not None:
        cfg.budget = lambda: budget
    return Agent(fake.client(max_retries=0), Ledger(daily_budget=100), mcp, cfg), fake
