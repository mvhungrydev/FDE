import json
from pathlib import Path

import pytest
from llmdesk.costs import Ledger
from mcp import Client
from shipfast_mcp.ratelimit import RateLimiter
from shipfast_mcp.server import build_server
from shipfast_mcp.store import Store

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def golden() -> list[dict]:
    return [json.loads(x) for x in (DATA / "golden.jsonl").read_text().splitlines()]


@pytest.fixture(scope="session")
def charges() -> dict[str, float]:
    return json.loads((DATA / "charges.json").read_text())


@pytest.fixture
async def mcp():
    server = build_server(Store.load(DATA), limiter=RateLimiter(rate=1000, burst=1000))
    async with Client(server) as client:
        yield client


@pytest.fixture
def ledger() -> Ledger:
    return Ledger(daily_budget=100)
