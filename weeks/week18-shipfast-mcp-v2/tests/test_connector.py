from shipfast_mcp.connector import BETA, READ_TOOLS, ask, connector_request
from tests.fakeapi import FakeClaude, message


def test_connector_request_shape():
    body = connector_request("hi", "https://mcp.shipfast.test/mcp", "tok")
    (server,) = body["mcp_servers"]
    assert server == {
        "type": "url",
        "url": "https://mcp.shipfast.test/mcp",
        "name": "shipfast",
        "authorization_token": "tok",
    }
    (toolset,) = body["tools"]
    assert toolset["mcp_server_name"] == server["name"]  # every server needs one toolset
    assert toolset["default_config"] == {"enabled": False}  # an allowlist
    assert set(toolset["configs"]) == set(READ_TOOLS)
    assert all(c == {"enabled": True} for c in toolset["configs"].values())
    assert "configs" not in connector_request("hi", "u", "t", read_only=False)["tools"][0]


def test_sdk_sends_it_with_the_beta_header():
    fake = FakeClaude(
        message(
            [
                {
                    "type": "mcp_tool_use",
                    "id": "mcptoolu_1",
                    "name": "get_shipment",
                    "server_name": "shipfast",
                    "input": {"shipment_id": "SH-0007147"},
                },
                {
                    "type": "mcp_tool_result",
                    "tool_use_id": "mcptoolu_1",
                    "is_error": False,
                    "content": [{"type": "text", "text": '{"status": "in_transit"}'}],
                },
                {"type": "text", "text": "It is in transit."},
            ]
        )
    )
    seen = {}
    original = fake.handle

    def spy(request):
        seen["beta"] = request.headers.get("anthropic-beta")
        return original(request)

    fake.handle = spy
    reply = ask(fake.client(), "Where is SH-0007147?", "https://mcp.shipfast.test/mcp", "tok")
    assert BETA in seen["beta"]
    sent = fake.requests[0]
    assert sent["mcp_servers"][0]["url"] == "https://mcp.shipfast.test/mcp"
    assert "betas" not in sent  # it went in the header
    assert [b.type for b in reply.content] == ["mcp_tool_use", "mcp_tool_result", "text"]
