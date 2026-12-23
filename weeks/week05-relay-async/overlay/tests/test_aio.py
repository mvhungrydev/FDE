"""Tests for relay.aio.AsyncApiClient."""

import asyncio
import random

import httpx
import pytest

from relay.aio import AsyncApiClient
from relay.errors import PermanentError, TransientError
from relay.ratelimit import TokenBucket
from relay.retry import RetryPolicy

from .conftest import Script, json_reply

BASE = "https://api.example.com/v1"


def make(script: Script, sleeps: list[float], **kwargs) -> AsyncApiClient:
    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    http = httpx.AsyncClient(transport=httpx.MockTransport(script))
    return AsyncApiClient(BASE, http, sleep=fake_sleep, rng=random.Random(1), **kwargs)


def test_returns_json():
    script = Script(json_reply({"id": 7}))
    assert asyncio.run(make(script, []).get_json("customers/7")) == {"id": 7}
    assert str(script.requests[0].url) == f"{BASE}/customers/7"


def test_retries_then_succeeds():
    sleeps: list[float] = []
    script = Script(json_reply({}, status=503), httpx.ReadTimeout("slow"), json_reply({"ok": 1}))
    assert asyncio.run(make(script, sleeps).get_json("x")) == {"ok": 1}
    assert len(sleeps) == 2


def test_honours_retry_after():
    sleeps: list[float] = []
    script = Script(json_reply({}, status=429, **{"Retry-After": "3"}), json_reply({}))
    asyncio.run(make(script, sleeps, policy=RetryPolicy(base_delay=0.1)).get_json("x"))
    assert sleeps == [3.0]


def test_gives_up():
    script = Script(*[json_reply({}, status=500) for _ in range(2)])
    client = make(script, [], policy=RetryPolicy(max_attempts=2))
    with pytest.raises(TransientError):
        asyncio.run(client.get_json("x"))


def test_gives_up_on_timeouts():
    script = Script(httpx.ConnectError("no"), httpx.ConnectError("no"))
    with pytest.raises(TransientError):
        asyncio.run(make(script, [], policy=RetryPolicy(max_attempts=2)).get_json("x"))


def test_permanent_error_not_retried():
    sleeps: list[float] = []
    with pytest.raises(PermanentError):
        asyncio.run(make(Script(json_reply({}, status=404)), sleeps).get_json("x"))
    assert sleeps == []


def test_limiter_is_used_for_every_attempt():
    class CountingBucket(TokenBucket):
        taken = 0

        async def acquire(self, tokens: float = 1.0) -> None:
            CountingBucket.taken += 1

    script = Script(json_reply({}, status=503), json_reply({}))
    asyncio.run(make(script, [], limiter=CountingBucket(1, 1)).get_json("x"))
    assert CountingBucket.taken == 2


def test_fetch_many_reports_each_path():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/3"):
            return httpx.Response(404, json={})
        return httpx.Response(200, json={"path": request.url.path})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = AsyncApiClient(BASE, http)
    paths = [f"customers/{n}" for n in range(1, 6)]
    results = asyncio.run(client.fetch_many(paths, concurrency=2))
    assert list(results) == paths
    assert [r.ok for r in results.values()] == [True, True, False, True, True]
    assert isinstance(results["customers/3"].error, PermanentError)
