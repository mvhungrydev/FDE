"""Two instances of the server behind one URL: does a confirmation survive the hop?"""

import httpx2
import pytest

from tests.conftest import start
from tests.tokens import TestIdP

META = {
    "_meta": {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientInfo": {"name": "raw", "version": "0"},
        "io.modelcontextprotocol/clientCapabilities": {"elicitation": {"form": {}}},
    }
}
CALL = {"name": "hold_shipment", "arguments": {"shipment_id": "SH-0007147", "reason": "dock moved"}}


def post(port: int, token: str, params: dict, id_: int) -> dict:
    """One tools/call, sent the way any 2026-07-28 client sends it (headers included)."""
    r = httpx2.post(
        f"http://127.0.0.1:{port}/mcp",
        json={"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": params | META},
        headers={
            "Authorization": f"Bearer {token}",
            "MCP-Protocol-Version": "2026-07-28",
            "Mcp-Method": "tools/call",
            "Mcp-Name": "hold_shipment",
            "Accept": "application/json, text/event-stream",
        },
        timeout=10,
    )
    return r.json()


def first_round_then_retry(tmp_path, state_keys, retry_user="dana"):
    idp = TestIdP()
    a, port_a, stop_a = start(tmp_path, idp, state_keys=state_keys, name="a")
    b, port_b, stop_b = start(tmp_path, idp, url=a.url, state_keys=state_keys, name="b")
    try:
        token = idp.mint(
            a.url, sub="dana", scope="shipfast.read shipfast.write", groups=["ShipFast-Ops"]
        )
        first = post(port_a, token, CALL, 1)["result"]  # instance A asks
        assert first["resultType"] == "input_required"
        (key,) = first["inputRequests"]
        retry_token = (
            token
            if retry_user == "dana"
            else idp.mint(
                a.url, sub=retry_user, scope="shipfast.read shipfast.write", groups=["ShipFast-Ops"]
            )
        )
        answer = {
            "inputResponses": {key: {"action": "accept", "content": {"confirm": True}}},
            "requestState": first["requestState"],
        }
        second = post(port_b, retry_token, CALL | answer, 2)  # instance B gets the answer
        return second, b.store.shipments["SH-0007147"].status
    finally:
        stop_a()
        stop_b()


def test_without_shared_keys_the_retry_fails_on_another_instance(tmp_path):
    reply, status = first_round_then_retry(tmp_path, state_keys=())
    assert "error" in reply and status == "in_transit"


def test_with_shared_keys_any_instance_can_finish_it(tmp_path):
    reply, status = first_round_then_retry(tmp_path, state_keys=("a" * 32,))
    assert reply["result"]["structuredContent"]["held"] is True and status == "on_hold"


def test_state_is_bound_to_the_user_who_was_asked(tmp_path):
    reply, status = first_round_then_retry(tmp_path, state_keys=("a" * 32,), retry_user="eve")
    assert "error" in reply and status == "in_transit"


@pytest.mark.parametrize("bad", ["", "v1.garbage"])
def test_tampered_state_is_refused(tmp_path, bad):
    idp = TestIdP()
    a, port, stop = start(tmp_path, idp, state_keys=("a" * 32,))
    try:
        token = idp.mint(a.url, scope="shipfast.read shipfast.write", groups=["ShipFast-Ops"])
        reply = post(
            port,
            token,
            CALL
            | {
                "inputResponses": {"x": {"action": "accept", "content": {"confirm": True}}},
                "requestState": bad,
            },
            1,
        )
        assert reply["error"]["message"] == "Invalid or expired requestState"
        assert a.store.shipments["SH-0007147"].status == "in_transit"
    finally:
        stop()


def test_an_answer_nobody_asked_for_is_ignored(tmp_path):
    """A client cannot skip the question by sending an answer up front."""
    idp = TestIdP()
    a, port, stop = start(tmp_path, idp)
    try:
        token = idp.mint(a.url, scope="shipfast.read shipfast.write", groups=["ShipFast-Ops"])
        key = "shipfast_mcp.server:build_server.<locals>.confirm_hold"
        reply = post(
            port,
            token,
            CALL | {"inputResponses": {key: {"action": "accept", "content": {"confirm": True}}}},
            1,
        )
        assert reply["result"]["resultType"] == "input_required"  # asked again
        assert a.store.shipments["SH-0007147"].status == "in_transit"
    finally:
        stop()
