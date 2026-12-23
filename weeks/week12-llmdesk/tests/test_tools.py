import json

import pytest

from llmdesk.costs import Ledger
from llmdesk.tools import GET_SHIPMENT, ShipmentLookup, ToolError, ToolLoopLimit, run_tool_loop
from llmdesk.triage import DATA
from tests.fakeapi import FakeClaude, message, text, thinking, tool_use

LOOKUP = ShipmentLookup(DATA / "shipments.json")
REQUEST = {
    "model": "claude-sonnet-5-5",
    "max_tokens": 500,
    "messages": [{"role": "user", "content": "Where is SH-0007147?"}],
}


def loop(fake, lookup=LOOKUP, **kwargs):
    return run_tool_loop(
        fake.client(),
        Ledger(),
        tools={"get_shipment": lookup},
        tool_specs=[GET_SHIPMENT],
        purpose="t",
        **{**REQUEST, **kwargs},
    )


def test_lookup_validates_and_finds():
    assert LOOKUP(" sh-0007147 ")["location"] == "Waco, TX hub"
    with pytest.raises(ToolError, match="not a shipment id"):
        LOOKUP("7147")
    with pytest.raises(ToolError, match="no shipment"):
        LOOKUP("SH-0000000")


def test_one_tool_call_then_an_answer():
    fake = FakeClaude(
        message(
            [thinking("sig-1"), tool_use("get_shipment", {"shipment_id": "SH-0007147"})],
            stop="tool_use",
            model="claude-sonnet-5-5",
        ),
        message([text("It is at our Waco hub.")], model="claude-sonnet-5-5"),
    )
    run = loop(fake)
    assert run.text == "It is at our Waco hub." and run.turns == 2
    assert run.tool_calls == [("get_shipment", {"shipment_id": "SH-0007147"})]
    second = fake.requests[1]["messages"]
    assistant, results = second[1], second[2]
    assert assistant["content"][0] == {
        "type": "thinking",
        "thinking": "",
        "signature": "sig-1",
    }  # sent back unchanged
    result = results["content"][0]
    assert result["tool_use_id"] == "toolu_1"
    assert json.loads(result["content"])["status"] == "in_transit"


def test_tool_errors_go_back_to_the_model():
    fake = FakeClaude(
        message(
            [
                tool_use("get_shipment", {"shipment_id": "SH-0000000"}),
                tool_use("delete_everything", {}, id_="toolu_2"),
            ],
            stop="tool_use",
        ),
        message([text("I couldn't find that shipment.")]),
    )
    loop(fake)
    results = fake.requests[1]["messages"][2]["content"]
    assert [r["is_error"] for r in results] == [True, True]
    assert "no shipment" in results[0]["content"]
    assert "unknown tool" in results[1]["content"]


def test_crashing_tools_do_not_leak_details():
    def broken(shipment_id):
        raise RuntimeError("password=hunter2 at db.internal:5432")

    fake = FakeClaude(
        message([tool_use("get_shipment", {"shipment_id": "SH-0007147"})], stop="tool_use"),
        message([text("Sorry.")]),
    )
    loop(fake, lookup=broken)
    result = fake.requests[1]["messages"][2]["content"][0]
    assert result["is_error"] and "hunter2" not in result["content"]


def test_turn_limit():
    again = message([tool_use("get_shipment", {"shipment_id": "SH-0007147"})], stop="tool_use")
    fake = FakeClaude(again, again, again)
    with pytest.raises(ToolLoopLimit):
        loop(fake, max_turns=3)
