"""Let the Claude API call your deployed server itself: the Messages API MCP connector.

Your code sends no tool definitions and runs no tool loop: Anthropic's API connects to
the server, lists its tools, calls them, and returns mcp_tool_use / mcp_tool_result
blocks in the reply. Only tools are supported (no resources or prompts), the URL must be
public HTTPS, and authorization_token is the OAuth access token your server checks.

    SHIPFAST_MCP_URL=https://mcp.shipfast.example/mcp SHIPFAST_MCP_TOKEN=... \\
    uv run python -m shipfast_mcp.connector "Where is SH-0007147?"
"""

from __future__ import annotations

import os
import sys
from typing import Any

import anthropic
from llmdesk.client import SMART_MODEL, make_client  # noqa: F401 - SMART_MODEL in TODO 9

BETA = "mcp-client-2026-11-21"
READ_TOOLS = ("find_customers", "get_shipment", "list_shipments", "tickets_for", "search_policies")


def connector_request(
    question: str, url: str, token: str, *, read_only: bool = True
) -> dict[str, Any]:
    """The request body. read_only=True allows only the read tools: the API connector has
    no way to ask a user to confirm, so the action stays off. An allowlist, not a denylist:
    a tool added to the server next month stays off until someone decides otherwise."""
    toolset: dict[str, Any] = {"type": "mcp_toolset", "mcp_server_name": "shipfast"}
    if read_only:
        toolset["default_config"] = {"enabled": False}
        toolset["configs"] = {name: {"enabled": True} for name in READ_TOOLS}
    return {
        "model": SMART_MODEL,
        "max_tokens": 2000,
        "messages": [{"role": "user", "content": question}],
        "mcp_servers": [
            {"type": "url", "url": url, "name": "shipfast", "authorization_token": token}
        ],
        "tools": [toolset],
        "betas": [BETA],
    }


def ask(client: anthropic.Anthropic, question: str, url: str, token: str) -> Any:
    return client.beta.messages.create(**connector_request(question, url, token))


def main() -> None:
    reply = ask(
        make_client(), sys.argv[1], os.environ["SHIPFAST_MCP_URL"], os.environ["SHIPFAST_MCP_TOKEN"]
    )
    for block in reply.content:
        if block.type == "mcp_tool_use":
            print(f"[called {block.name} {block.input}]")
        elif block.type == "text":
            print(block.text)


if __name__ == "__main__":
    main()
