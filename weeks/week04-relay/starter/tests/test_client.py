"""Tests for ApiClient.get_json."""

import logging

import httpx
import pytest

from relay.client import ApiClient
from relay.errors import AuthError, PermanentError, TransientError
from relay.retry import RetryPolicy

from .conftest import Script, json_reply

BASE = "https://api.example.com/v1"


class StaticToken:
    """A token provider that hands out numbered tokens: t1, then t2 after invalidate()."""

    def __init__(self) -> None:
        self.issued = 1
        self.invalidations = 0

    def token(self) -> str:
        return f"t{self.issued}"

    def invalidate(self) -> None:
        self.invalidations += 1
        self.issued += 1


def make(script, fake_sleep, rng, **kwargs) -> ApiClient:
    return ApiClient(BASE, script.client(), sleep=fake_sleep, rng=rng, **kwargs)


# --- Stage 4: the happy path ------------------------------------------------------


def test_returns_json_and_builds_the_url(fake_sleep, rng):
    script = Script(json_reply({"id": 7}))
    client = make(script, fake_sleep, rng)
    assert client.get_json("/customers/7", {"expand": "orders"}) == {"id": 7}
    [request] = script.requests
    assert str(request.url) == "https://api.example.com/v1/customers/7?expand=orders"


def test_sends_bearer_token(fake_sleep, rng):
    script = Script(json_reply({}))
    make(script, fake_sleep, rng, auth=StaticToken()).get_json("x")
    assert script.requests[0].headers["Authorization"] == "Bearer t1"


def test_no_auth_header_without_a_provider(fake_sleep, rng):
    script = Script(json_reply({}))
    make(script, fake_sleep, rng).get_json("x")
    assert "Authorization" not in script.requests[0].headers


# --- Stage 4: retries -----------------------------------------------------------------


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_retries_transient_statuses(status, fake_sleep, sleeps, rng):
    script = Script(json_reply({}, status=status), json_reply({"ok": True}))
    assert make(script, fake_sleep, rng).get_json("x") == {"ok": True}
    assert len(script.requests) == 2
    assert len(sleeps) == 1


@pytest.mark.parametrize(
    "error",
    [httpx.ReadTimeout("slow"), httpx.ConnectError("refused"), httpx.RemoteProtocolError("x")],
)
def test_retries_network_failures(error, fake_sleep, rng):
    script = Script(error, json_reply({"ok": True}))
    assert make(script, fake_sleep, rng).get_json("x") == {"ok": True}


def test_gives_up_after_max_attempts(fake_sleep, sleeps, rng):
    script = Script(*[json_reply({}, status=503) for _ in range(3)])
    client = make(script, fake_sleep, rng, policy=RetryPolicy(max_attempts=3))
    with pytest.raises(TransientError) as caught:
        client.get_json("x")
    assert caught.value.status == 503
    assert len(script.requests) == 3
    assert len(sleeps) == 2  # no pointless sleep after the last attempt


def test_gives_up_on_repeated_timeouts(fake_sleep, rng):
    script = Script(*[httpx.ReadTimeout("slow") for _ in range(2)])
    client = make(script, fake_sleep, rng, policy=RetryPolicy(max_attempts=2))
    with pytest.raises(TransientError) as caught:
        client.get_json("x")
    assert isinstance(caught.value.__cause__, httpx.ReadTimeout)


def test_honours_retry_after(fake_sleep, sleeps, rng):
    script = Script(json_reply({}, status=429, **{"Retry-After": "7"}), json_reply({}))
    make(script, fake_sleep, rng, policy=RetryPolicy(base_delay=0.1)).get_json("x")
    assert sleeps == [7.0]


def test_backoff_grows(fake_sleep, sleeps, rng):
    script = Script(*[json_reply({}, status=503) for _ in range(4)], json_reply({}))
    policy = RetryPolicy(base_delay=1, max_delay=100)
    make(script, fake_sleep, rng, policy=policy).get_json("x")
    ceilings = [1, 2, 4, 8]
    assert all(0 <= s <= c for s, c in zip(sleeps, ceilings, strict=True))


@pytest.mark.parametrize("status", [400, 403, 404, 422])
def test_permanent_errors_are_not_retried(status, fake_sleep, sleeps, rng):
    script = Script(json_reply({"error": "no"}, status=status))
    with pytest.raises(PermanentError) as caught:
        make(script, fake_sleep, rng).get_json("x")
    assert caught.value.status == status
    assert sleeps == []


def test_retries_are_logged(fake_sleep, rng, caplog):
    script = Script(json_reply({}, status=503), json_reply({}))
    with caplog.at_level(logging.WARNING, logger="relay"):
        make(script, fake_sleep, rng).get_json("x")
    assert "retrying" in caplog.text and "503" in caplog.text


# --- Stage 4: token refresh --------------------------------------------------------------


def test_401_refreshes_the_token_once(fake_sleep, rng):
    auth = StaticToken()
    script = Script(json_reply({}, status=401), json_reply({"ok": True}))
    assert make(script, fake_sleep, rng, auth=auth).get_json("x") == {"ok": True}
    assert [r.headers["Authorization"] for r in script.requests] == ["Bearer t1", "Bearer t2"]
    assert auth.invalidations == 1


def test_second_401_is_an_auth_error(fake_sleep, rng):
    script = Script(json_reply({}, status=401), json_reply({}, status=401))
    with pytest.raises(AuthError):
        make(script, fake_sleep, rng, auth=StaticToken()).get_json("x")


def test_401_without_auth_is_an_auth_error(fake_sleep, rng):
    with pytest.raises(AuthError):
        make(Script(json_reply({}, status=401)), fake_sleep, rng).get_json("x")
