import httpx2
import pytest

pytestmark = pytest.mark.anyio

OPS = {"groups": ["ShipFast-Ops"]}
WACO = {"shipfast_customer": "CRM-00566"}  # a customer's own staff member
RW = "shipfast.read shipfast.write"


def test_no_token_gets_401_and_where_to_sign_in(http_server):
    r = httpx2.post(
        http_server.url, json={"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {}}
    )
    assert r.status_code == 401
    challenge = r.headers["www-authenticate"]
    assert challenge.startswith("Bearer ") and "resource_metadata=" in challenge
    meta_url = http_server.url.replace("/mcp", "/.well-known/oauth-protected-resource/mcp")
    assert meta_url in challenge
    meta = httpx2.get(meta_url).json()
    assert meta["resource"] == http_server.url
    assert meta["authorization_servers"] == ["https://login.shipfast.test/"]
    assert set(meta["scopes_supported"]) == {"shipfast.read", "shipfast.write"}


def test_wrong_audience_401_and_missing_scope_403(http_server):
    headers = {"Accept": "application/json, text/event-stream"}
    body = {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {}}
    other = http_server.idp.mint("https://api.other.test/", **OPS)
    r = httpx2.post(
        http_server.url, json=body, headers=headers | {"Authorization": f"Bearer {other}"}
    )
    assert r.status_code == 401
    no_read = http_server.token(scope="shipfast.write", **OPS)
    r = httpx2.post(
        http_server.url, json=body, headers=headers | {"Authorization": f"Bearer {no_read}"}
    )
    assert r.status_code == 403
    assert 'error="insufficient_scope"' in r.headers["www-authenticate"]
    scope = r.headers["www-authenticate"].split('scope="')[-1].split('"')[0]
    assert "shipfast.read" in scope.split()  # the SDK lists every supported scope here


def test_health_check_needs_no_token(http_server):
    r = httpx2.get(http_server.url.replace("/mcp", "/healthz"))
    assert r.status_code == 200 and r.json()["ok"] is True


async def test_ops_sees_everyone_customer_sees_only_themselves(http_server):
    async with http_server.client(http_server.token(**OPS)) as ops:
        found = await ops.call_tool("find_customers", {"query": "a", "limit": 25})
        everyone = [c for c in http_server.store.customers.values() if "a" in c.name.lower()]
        assert len(found.structured_content["result"]) == len(everyone) > 1
        r = await ops.call_tool("get_shipment", {"shipment_id": "SH-0007147"})
        assert not r.is_error
    async with http_server.client(http_server.token(sub="mia", **WACO)) as mia:
        found = await mia.call_tool("find_customers", {"query": "a", "limit": 25})
        assert [c["key"] for c in found.structured_content["result"]] == ["CRM-00566"]
        mine = await mia.call_tool("list_shipments", {"customer_key": "CRM-00566"})
        assert not mine.is_error and mine.structured_content["items"]


async def test_hidden_looks_exactly_like_missing(http_server):
    async with http_server.client(http_server.token(sub="mia", **WACO)) as mia:
        hidden = await mia.call_tool("get_shipment", {"shipment_id": "SH-0007147"})
        missing = await mia.call_tool("get_shipment", {"shipment_id": "SH-9999999"})
        assert hidden.is_error and missing.is_error
        assert hidden.content[0].text.replace("0007147", "N") == missing.content[0].text.replace(
            "9999999", "N"
        )
        other = await mia.call_tool("list_shipments", {"customer_key": "CRM-00579"})
        assert other.is_error and "no customer CRM-00579" in other.content[0].text


async def test_hold_asks_then_holds(http_server):
    async with http_server.client(http_server.token(scope=RW, **OPS)) as dana:
        r = await dana.call_tool(
            "hold_shipment", {"shipment_id": "SH-0007147", "reason": "customer moved the dock"}
        )
    assert r.structured_content["held"] is True
    assert http_server.store.shipments["SH-0007147"].status == "on_hold"
    assert len(http_server.elicitations) == 1
    question = http_server.elicitations[0]
    assert "SH-0007147" in question and "customer moved the dock" in question
    assert http_server.store.holds[0]["by"] == "dana"
    tools = [e["tool"] for e in http_server.audit.records]
    # stateless: the check runs on the first round AND on the retry that carries the answer
    assert tools == ["hold_shipment:check", "hold_shipment:check", "hold_shipment"]
    assert http_server.audit.records[-1]["outcome"] == "ok"


async def test_declined_hold_changes_nothing(http_server):
    async with http_server.client(http_server.token(scope=RW, **OPS), answer="decline") as c:
        r = await c.call_tool("hold_shipment", {"shipment_id": "SH-0007147", "reason": "x"})
    assert r.structured_content["held"] is False
    assert http_server.store.shipments["SH-0007147"].status == "in_transit"
    assert http_server.audit.records[-1]["outcome"] == "declined"


async def test_nobody_is_asked_to_confirm_what_they_cannot_do(http_server):
    store = http_server.store
    delivered = next(
        s.shipment_id
        for s in store.shipments.values()
        if s.status == "delivered" and s.customer_key == "CRM-00579"
    )
    cases = [
        (http_server.token(scope="shipfast.read", **OPS), "SH-0007147", "shipfast.write"),
        (http_server.token(sub="mia", scope=RW, **WACO), "SH-0007147", "no shipment"),
        (http_server.token(scope=RW, **OPS), delivered, "only shipments in transit"),
    ]
    for token, sid, expect in cases:
        async with http_server.client(token) as c:
            r = await c.call_tool("hold_shipment", {"shipment_id": sid, "reason": "test"})
        assert r.is_error and expect in r.content[0].text
    assert http_server.elicitations == []  # never asked
    assert store.shipments["SH-0007147"].status == "in_transit"
    denials = [e for e in http_server.audit.records if e["tool"] == "hold_shipment:check"]
    assert [e["outcome"] for e in denials] == ["error", "error", "error"]


async def test_a_client_that_cannot_ask_its_user_cannot_hold(http_server):
    from mcp import MCPError

    async with http_server.client(http_server.token(scope=RW, **OPS), answer=None) as c:
        with pytest.raises(MCPError, match="elicitation"):
            await c.call_tool("hold_shipment", {"shipment_id": "SH-0007147", "reason": "x"})
    assert http_server.store.shipments["SH-0007147"].status == "in_transit"


async def test_rate_limit_per_person(http_server):
    http_server.limiter.burst = 3
    async with http_server.client(http_server.token(**OPS)) as c:
        results = [
            await c.call_tool("get_shipment", {"shipment_id": "SH-0007147"}) for _ in range(4)
        ]
    assert [r.is_error for r in results] == [False, False, False, True]
    assert "retry in" in results[-1].content[0].text
    async with http_server.client(http_server.token(sub="ray", **OPS)) as ray:
        assert not (await ray.call_tool("get_shipment", {"shipment_id": "SH-0007147"})).is_error


async def test_every_call_is_audited_with_who(http_server):
    async with http_server.client(http_server.token(sub="mia", **WACO)) as mia:
        await mia.call_tool("get_shipment", {"shipment_id": "SH-0007147"})
    entry = http_server.audit.records[-1]
    assert entry["subject"] == "mia" and entry["client_id"] == "test-client"
    assert entry["tool"] == "get_shipment" and entry["outcome"] == "error"
    assert (http_server.audit.path.read_text().count("\n")) == len(http_server.audit.records)
