"""Use the MCP server from your own Claude application.

Desktop clients (Claude, IDEs) speak MCP for you. In your own code, you are the host:
list the server's tools, offer them to Claude as tool definitions, and when Claude
asks for one, call it through MCP and send the result back.

    uv run shipfast-ask "Which of CRM-00579's shipments are stuck in exception?"
"""

from __future__ import annotations

import argparse
import asyncio
import json  # noqa: F401 - used in TODO 7
import sys
from typing import Any

import anthropic
from llmdesk.client import SMART_MODEL, complete, make_client
from llmdesk.costs import Ledger
from mcp import Client
from mcp.client.stdio import StdioServerParameters


async def anthropic_tools(mcp: Client) -> list[dict[str, Any]]:
    """MCP tool listings -> Claude tool definitions."""
    listing = await mcp.list_tools()
    return [
        {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
        for t in listing.tools
    ]


async def call_as_tool_result(mcp: Client, tool_use: Any) -> dict[str, Any]:
    """Run one of Claude's tool_use blocks through MCP; return the tool_result block."""
    result = await mcp.call_tool(tool_use.name, dict(tool_use.input))
    if result.structured_content is not None:
        text = json.dumps(result.structured_content)
    else:
        text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
    block: dict[str, Any] = {"type": "tool_result", "tool_use_id": tool_use.id, "content": text}
    if result.is_error:
        block["is_error"] = True
    return block


async def ask(
    claude: anthropic.Anthropic,
    ledger: Ledger,
    mcp: Client,
    question: str,
    *,
    model: str = SMART_MODEL,
    max_turns: int = 8,
) -> tuple[str, list[str]]:
    """Answer a question with the MCP server's tools. Returns (answer, tools called)."""
    tools = await anthropic_tools(mcp)
    discovered = mcp.instructions or ""
    messages: list[dict[str, Any]] = [{"role": "user", "content": question}]
    called: list[str] = []
    for _ in range(max_turns):
        # A blocking call inside async code: fine for a one-question CLI (nothing else is
        # waiting), wrong for a server handling many users at once.
        reply = complete(
            claude,
            ledger,
            purpose="mcp-ask",
            model=model,
            max_tokens=2000,
            system=f"You help ShipFast's operations team.\n\n{discovered}",
            tools=tools,
            messages=messages,
        )
        message = reply.message
        if message.stop_reason != "tool_use":
            return reply.text, called
        messages.append({"role": "assistant", "content": message.content})
        results = []
        for block in message.content:
            if block.type == "tool_use":
                called.append(block.name)
                results.append(await call_as_tool_result(mcp, block))
        messages.append({"role": "user", "content": results})
    raise RuntimeError(f"no answer after {max_turns} turns")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask Claude, with ShipFast's MCP tools")
    parser.add_argument("question")
    args = parser.parse_args()

    async def run() -> None:
        server = StdioServerParameters(command=sys.executable, args=["-m", "shipfast_mcp"])
        async with Client(server) as mcp:
            answer, called = await ask(make_client(), Ledger(), mcp, args.question)
        print(answer)
        print(f"\n(tools used: {', '.join(called) or 'none'})")

    asyncio.run(run())
