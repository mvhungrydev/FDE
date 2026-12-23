"""Shared test helpers: a scripted fake server, a fake clock and a fake sleep."""

import random
from collections.abc import Callable

import httpx
import pytest

Reply = httpx.Response | Exception


class Script:
    """A transport that plays back replies in order and records every request.

    Each reply is an httpx.Response, or an exception to raise (e.g. httpx.ReadTimeout).
    """

    def __init__(self, *replies: Reply) -> None:
        self.replies = list(replies)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.replies:
            raise AssertionError(f"unexpected extra request: {request.method} {request.url}")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self))


class FakeClock:
    """A clock you move by hand: clock.now += 60."""

    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def sleeps() -> list[float]:
    """Collects the delays a client asked to sleep for, without actually sleeping."""
    return []


@pytest.fixture
def fake_sleep(sleeps: list[float]) -> Callable[[float], None]:
    return sleeps.append


@pytest.fixture
def rng() -> random.Random:
    return random.Random(42)


def json_reply(body: object, status: int = 200, **headers: str) -> httpx.Response:
    return httpx.Response(status, json=body, headers=headers)
