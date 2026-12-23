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


# ---------- Week 18: the server over HTTP, with a pretend identity provider ----------

import socket  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402

import httpx2  # noqa: E402
import uvicorn  # noqa: E402

from shipfast_mcp.audit import AuditLog  # noqa: E402
from shipfast_mcp.auth import keys_from_jwks  # noqa: E402
from shipfast_mcp.http import HttpSettings, make_app  # noqa: E402
from shipfast_mcp.ratelimit import RateLimiter  # noqa: E402
from tests.tokens import ISSUER, TestIdP  # noqa: E402


class Bearer(httpx2.Auth):
    def __init__(self, token: str) -> None:
        self.token = token

    def auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {self.token}"
        yield request


@dataclass
class Running:
    url: str
    idp: TestIdP
    store: Store
    audit: AuditLog
    limiter: RateLimiter
    elicitations: list = field(default_factory=list)

    def token(self, **kw) -> str:
        return self.idp.mint(self.url, **kw)

    def client(self, token: str, answer: str | None = "accept") -> Client:
        """An MCP client over HTTP. answer=None: a client that cannot ask its user."""

        async def ask_user(context, params):
            from mcp.types import ElicitResult

            self.elicitations.append(params.message)
            return ElicitResult(
                action=answer, content={"confirm": True} if answer == "accept" else None
            )

        extra = {} if answer is None else {"elicitation_callback": ask_user}
        return Client(self.url, auth=Bearer(token), **extra)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start(
    tmp_path,
    idp: TestIdP,
    *,
    port: int | None = None,
    url: str | None = None,
    state_keys: tuple[str, ...] = (),
    name: str = "a",
):
    """Start one server instance in a thread. Two calls with the same url = two instances
    of one service (as behind a load balancer)."""
    port = port or free_port()
    url = url or f"http://127.0.0.1:{port}/mcp"
    store = Store.load()  # a fresh copy: tests change shipments
    audit = AuditLog(tmp_path / f"audit-{name}.jsonl")
    limiter = RateLimiter(rate=1.0, burst=50)
    settings = HttpSettings(
        issuer=ISSUER,
        resource_url=url,
        state_keys=state_keys,
        load_keys=lambda: keys_from_jwks(idp.jwks()),
    )
    app = make_app(store, settings, audit=audit, limiter=limiter)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.02)

    def stop() -> None:
        server.should_exit = True
        thread.join(5)

    return Running(url, idp, store, audit, limiter), port, stop


@pytest.fixture
def http_server(tmp_path):
    running, _, stop = start(tmp_path, TestIdP())
    yield running
    stop()
