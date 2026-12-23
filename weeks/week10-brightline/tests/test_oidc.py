import time

import httpx
import jwt
import pytest

from brightline.oidc import (
    OidcConfig,
    TokenError,
    fetch_jwks,
    load_jwks,
    roles_from_claims,
    verify_token,
)
from tests.idp import AUDIENCE, ISSUER, FakeIdP

CONFIG = OidcConfig(issuer=ISSUER, audience=AUDIENCE)


@pytest.fixture(scope="module")
def idp():
    return FakeIdP()


@pytest.fixture(scope="module")
def keys(idp):
    return load_jwks(idp.jwks())


def test_a_good_token_verifies(idp, keys):
    claims = verify_token(idp.token(), keys, CONFIG)
    assert claims["sub"] == "user-123"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "api://someone-else"},
        {"iss": "https://evil.example"},
        {"exp": int(time.time()) - 120},
        {"sub": None},
    ],
    ids=["audience", "issuer", "expired", "no-subject"],
)
def test_wrong_claims_are_rejected(idp, keys, overrides):
    with pytest.raises(TokenError):
        verify_token(idp.token(**overrides), keys, CONFIG)


def test_small_clock_skew_is_forgiven(idp, keys):
    verify_token(idp.token(exp=int(time.time()) - 30), keys, CONFIG)


def test_another_idps_key_is_rejected(keys):
    imposter = FakeIdP()  # same kid, different private key
    with pytest.raises(TokenError):
        verify_token(imposter.token(), keys, CONFIG)


def test_unknown_kid_is_rejected(idp, keys):
    with pytest.raises(TokenError, match="kid"):
        verify_token(idp.token(headers={"kid": "rotated-away"}), keys, CONFIG)


def test_unsigned_tokens_are_rejected(keys):
    forged = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": "admin",
            "iat": int(time.time()),
            "exp": int(time.time()) + 60,
        },
        key=None,
        algorithm="none",
        headers={"kid": "key-2026-12"},
    )
    with pytest.raises(TokenError, match="algorithm"):
        verify_token(forged, keys, CONFIG)


def test_nonce_must_match_when_given(idp, keys):
    token = idp.token(nonce="n-abc")
    assert verify_token(token, keys, CONFIG, nonce="n-abc")["nonce"] == "n-abc"
    with pytest.raises(TokenError, match="nonce"):
        verify_token(token, keys, CONFIG, nonce="n-xyz")


def test_garbage_is_rejected(keys):
    with pytest.raises(TokenError):
        verify_token("not.a.token", keys, CONFIG)


def test_roles_come_only_from_known_groups():
    role_map = {"BL-Dispatch": "dispatcher", "BL-Tech": "technician"}
    assert roles_from_claims({"groups": ["BL-Dispatch", "Everyone"]}, role_map) == {"dispatcher"}
    assert roles_from_claims({}, role_map) == set()


def test_discovery_fetches_the_keys(idp):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("openid-configuration"):
            return httpx.Response(
                200, json={"issuer": ISSUER, "jwks_uri": "https://login.brightline.example/keys"}
            )
        return httpx.Response(200, json=idp.jwks())

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        keys = fetch_jwks(ISSUER, client)
    assert verify_token(idp.token(), keys, CONFIG)["sub"] == "user-123"
