"""Tests for relay.auth."""

import base64
from urllib.parse import parse_qs

import pytest

from relay.auth import ClientCredentials
from relay.errors import AuthError

from .conftest import FakeClock, Script, json_reply

TOKEN_URL = "https://auth.example.com/oauth/token"


def token_reply(value: str, expires_in: int = 3600):
    return json_reply({"access_token": value, "token_type": "Bearer", "expires_in": expires_in})


def make(script: Script, clock: FakeClock | None = None, **kwargs) -> ClientCredentials:
    return ClientCredentials(
        TOKEN_URL, "my-id", "my-secret", script.client(), clock=clock or FakeClock(), **kwargs
    )


# --- Stage 3: ClientCredentials ----------------------------------------------------


def test_fetches_a_token_with_basic_auth_and_form_body():
    script = Script(token_reply("abc"))
    assert make(script, scope="read:customers").token() == "abc"
    [request] = script.requests
    assert request.method == "POST"
    expected = "Basic " + base64.b64encode(b"my-id:my-secret").decode()
    assert request.headers["Authorization"] == expected
    form = parse_qs(request.content.decode())
    assert form == {"grant_type": ["client_credentials"], "scope": ["read:customers"]}


def test_token_is_cached():
    script = Script(token_reply("abc"))
    provider = make(script)
    assert [provider.token(), provider.token(), provider.token()] == ["abc"] * 3
    assert len(script.requests) == 1


def test_token_refreshed_shortly_before_expiry():
    clock = FakeClock(now=0)
    script = Script(token_reply("first", expires_in=300), token_reply("second"))
    provider = make(script, clock=clock, skew=30)
    assert provider.token() == "first"
    clock.now = 269
    assert provider.token() == "first"
    clock.now = 270  # 30 seconds before expiry
    assert provider.token() == "second"


def test_invalidate_forces_a_new_token():
    script = Script(token_reply("first"), token_reply("second"))
    provider = make(script)
    provider.token()
    provider.invalidate()
    assert provider.token() == "second"


@pytest.mark.parametrize("status", [400, 401])
def test_bad_credentials_raise_auth_error(status):
    provider = make(Script(json_reply({"error": "invalid_client"}, status=status)))
    with pytest.raises(AuthError) as caught:
        provider.token()
    assert caught.value.status == status


def test_missing_expiry_defaults_to_an_hour():
    clock = FakeClock(now=0)
    script = Script(json_reply({"access_token": "abc"}), token_reply("new"))
    provider = make(script, clock=clock, skew=0)
    provider.token()
    clock.now = 3599
    assert provider.token() == "abc"
