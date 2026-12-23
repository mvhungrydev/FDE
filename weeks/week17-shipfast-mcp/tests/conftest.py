import pytest
from mcp import Client

from shipfast_mcp.server import build_server
from shipfast_mcp.store import Store


@pytest.fixture(scope="session")
def store() -> Store:
    return Store.load()


@pytest.fixture
async def mcp(store):
    """An MCP client connected to the server in-process: the real protocol, no subprocess."""
    async with Client(build_server(store)) as client:
        yield client


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
