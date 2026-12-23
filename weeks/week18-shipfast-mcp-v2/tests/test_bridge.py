import json
import sys

import pytest
from llmdesk.costs import Ledger
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from shipfast_mcp.bridge import anthropic_tools, ask, call_as_tool_result
from tests.fakeapi import FakeClaude, message, text, tool_use

pytestmark = pytest.mark.anyio


async def test_mcp_tools_become_claude_tools(mcp):
    tools = await anthropic_tools(mcp)
    assert [t["name"] for t in tools][:2] == ["find_customers", "get_shipment"]
    shipment = next(t for t in tools if t["name"] == "get_shipment")
    assert set(shipment) == {"name", "description", "input_schema"}
    assert shipment["input_schema"]["required"] == ["shipment_id"]
    assert "SH-" in shipment["description"]


class Use:  # the shape of an SDK tool_use block, enough for call_as_tool_result
    def __init__(self, name, input_, id_="toolu_9"):
        self.name, self.input, self.id = name, input_, id_


async def test_structured_result_goes_back_as_json(mcp, store):
    block = await call_as_tool_result(mcp, Use("get_shipment", {"shipment_id": "SH-0007147"}))
    assert block["type"] == "tool_result" and block["tool_use_id"] == "toolu_9"
    assert json.loads(block["content"]) == store.shipments["SH-0007147"].model_dump()
    assert "is_error" not in block


async def test_errors_go_back_flagged(mcp):
    block = await call_as_tool_result(mcp, Use("get_shipment", {"shipment_id": "nope"}))
    assert block["is_error"] is True and "not a shipment id" in block["content"]


async def test_ask_runs_the_loop_through_mcp(mcp, store):
    fake = FakeClaude(
        message([tool_use("get_shipment", {"shipment_id": "SH-0007147"})], stop="tool_use"),
        message([text("It is delivered.")]),
    )
    answer, called = await ask(fake.client(), Ledger(), mcp, "Where is SH-0007147?")
    assert answer == "It is delivered." and called == ["get_shipment"]
    first, second = fake.requests
    assert "Texas logistics" in first["system"]  # the server's own instructions
    assert len(first["tools"]) == 6
    result = second["messages"][-1]["content"][0]
    assert result["type"] == "tool_result"
    assert json.loads(result["content"])["shipment_id"] == "SH-0007147"


async def test_the_server_runs_over_stdio():
    """The way Claude Desktop and IDEs run it: a subprocess speaking JSON-RPC on stdin/stdout."""
    server = StdioServerParameters(command=sys.executable, args=["-m", "shipfast_mcp"])
    async with Client(server) as client:
        assert client.protocol_version == "2026-07-28"
        result = await client.call_tool("get_shipment", {"shipment_id": "SH-0007147"})
        assert result.structured_content["shipment_id"] == "SH-0007147"
