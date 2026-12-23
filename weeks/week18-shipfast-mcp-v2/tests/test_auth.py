import jwt
import pytest

from shipfast_mcp.access import Caller, caller_from_claims
from shipfast_mcp.auth import JwtVerifier, keys_from_jwks
from tests.tokens import ISSUER, TestIdP

pytestmark = pytest.mark.anyio
AUD = "https://mcp.shipfast.test/mcp"


@pytest.fixture
def idp():
    return TestIdP()


@pytest.fixture
def verifier(idp):
    def load():
        idp.loads += 1
        return keys_from_jwks(idp.jwks())

    return JwtVerifier(issuer=ISSUER, audience=AUD, load_keys=load)


async def test_good_token_becomes_an_access_token(idp, verifier):
    token = await verifier.verify_token(
        idp.mint(AUD, scope="shipfast.read shipfast.write", groups=["ShipFast-Ops"])
    )
    assert token.subject == "dana" and token.client_id == "test-client"
    assert token.scopes == ["shipfast.read", "shipfast.write"]
    assert token.resource == AUD and token.claims["groups"] == ["ShipFast-Ops"]


async def test_entra_style_scp_claim(idp, verifier):
    token = await verifier.verify_token(idp.mint(AUD, scope=None, scp="shipfast.read"))
    assert token.scopes == ["shipfast.read"]


@pytest.mark.parametrize(
    "change",
    [
        {"audience": "https://api.other.test/"},  # a token for another API
        {"issuer": "https://evil.test/"},
        {"lifetime": -120},  # expired beyond the leeway
    ],
)
async def test_tokens_not_for_us_are_refused(idp, verifier, change):
    args = {"audience": AUD} | change
    assert await verifier.verify_token(idp.mint(**args)) is None


async def test_forged_and_garbled_tokens_are_refused(idp, verifier):
    stranger = TestIdP()  # same kid, different key
    assert await verifier.verify_token(stranger.mint(AUD)) is None
    unsigned = jwt.encode(
        {"iss": ISSUER, "sub": "x", "aud": AUD, "exp": 9999999999}, None, algorithm="none"
    )
    assert await verifier.verify_token(unsigned) is None
    hs = jwt.encode(
        {"iss": ISSUER, "sub": "x", "aud": AUD, "exp": 9999999999},
        "secret-that-is-at-least-32-bytes-long!",
        algorithm="HS256",
        headers={"kid": "key-1"},
    )
    assert await verifier.verify_token(hs) is None
    assert await verifier.verify_token("not-a-jwt") is None


async def test_keys_are_cached_and_refreshed_on_rotation(idp, verifier):
    t = [1000.0]
    verifier.clock = lambda: t[0]
    for _ in range(3):
        assert await verifier.verify_token(idp.mint(AUD)) is not None
    assert idp.loads == 1  # one fetch, then the cache
    rotated = TestIdP(kid="key-2")
    idp.jwks = rotated.jwks  # the IdP rotates its key
    t[0] += 5
    assert await verifier.verify_token(rotated.mint(AUD)) is None  # too soon to refetch
    assert idp.loads == 1
    t[0] += 60
    assert await verifier.verify_token(rotated.mint(AUD)) is not None
    assert idp.loads == 2


def test_callers_from_claims():
    ops = caller_from_claims("dana", "c", ["shipfast.read"], {"groups": ["ShipFast-Ops"]})
    assert ops.customers is None and ops.can_see("CRM-00579")
    cust = caller_from_claims(
        "mia", "c", ["shipfast.read"], {"groups": ["Other"], "shipfast_customer": "CRM-00566"}
    )
    assert cust.can_see("CRM-00566") and not cust.can_see("CRM-00579")
    nobody = caller_from_claims("x", "c", ["shipfast.read"], {})
    assert not nobody.can_see("CRM-00579")
    assert Caller.local().can_see("CRM-00579")
