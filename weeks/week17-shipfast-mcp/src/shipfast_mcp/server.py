"""The ShipFast MCP server: read-only tools, policy resources, and prompts.

Run it over stdio (how desktop clients launch local servers):

    uv run shipfast-mcp

Every tool here is read-only. Week 18 adds actions, authentication and HTTP.
"""

from __future__ import annotations

import base64
import json
import re
from typing import Literal

from mcp import MCPError  # noqa: F401 - used in TODO 5
from mcp.server.mcpserver import MCPServer, UserMessage
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError  # noqa: F401 - TODO 4
from mcp.types import INVALID_PARAMS, ToolAnnotations  # noqa: F401 - TODO 5
from pydantic import BaseModel

from shipfast_mcp.store import Customer, Shipment, Store, Ticket, search_sections

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
SHIPMENT_ID = re.compile(r"^SH-\d{7}$")

INSTRUCTIONS = """ShipFast is a Texas logistics company. Use these tools to look up customers,
shipments and support tickets, and search ShipFast's customer-facing policies.
Shipment ids look like SH-0007147; customer keys look like CRM-00579.
Prefer find_customers before guessing a customer key."""


class ShipmentPage(BaseModel):
    items: list[Shipment]
    next_cursor: str | None  # pass back as `cursor` to get the next page; None = no more


class PolicyHit(BaseModel):
    uri: str  # read the whole document with resources/read
    title: str
    section: str
    text: str
    effective: str


def encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(f"o:{offset}".encode()).decode()


def decode_cursor(cursor: str) -> int:
    try:
        kind, _, value = base64.urlsafe_b64decode(cursor.encode()).decode().partition(":")
        offset = int(value)
    except (ValueError, UnicodeDecodeError):
        raise ToolError("invalid cursor: pass back next_cursor exactly as received") from None
    if kind != "o" or offset < 0:
        raise ToolError("invalid cursor: pass back next_cursor exactly as received")
    return offset


def build_server(store: Store) -> MCPServer:
    server = MCPServer("shipfast", title="ShipFast", version="0.1.0", instructions=INSTRUCTIONS)

    @server.tool(annotations=READ_ONLY)
    def find_customers(query: str, limit: int = 10) -> list[Customer]:
        """Find customers by part of their name or their customer key (CRM-xxxxx).
        Returns at most `limit` customers (1-25), best matches first."""
        # TODO 3: case-insensitive match on name or key; key matches first, then by name
        raise NotImplementedError("TODO 3")

    @server.tool(annotations=READ_ONLY)
    def get_shipment(shipment_id: str) -> Shipment:
        """Look up one shipment by its id (SH- followed by 7 digits): status, carrier,
        origin, destination, promised and delivered dates."""
        # TODO 1: normalise the id, check its format, look it up; errors the model can fix
        raise NotImplementedError("TODO 1")

    @server.tool(annotations=READ_ONLY)
    def list_shipments(
        customer_key: str,
        status: Literal["in_transit", "exception", "delivered", "cancelled"] | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> ShipmentPage:
        """A customer's shipments, newest first, optionally only one status. Results come in
        pages of `limit` (1-50); pass `next_cursor` back as `cursor` for the next page."""
        if customer_key not in store.customers:
            raise ToolError(f"no customer {customer_key}; use find_customers to get the key")
        # TODO 2: filter, sort newest first (ties by id), slice from the cursor, next cursor
        raise NotImplementedError("TODO 2")

    @server.tool(annotations=READ_ONLY)
    def tickets_for(
        customer_key: str | None = None, shipment_id: str | None = None
    ) -> list[Ticket]:
        """Support tickets for a customer, or about one shipment (give one of the two)."""
        if (customer_key is None) == (shipment_id is None):
            raise ToolError("give exactly one of customer_key or shipment_id")
        rows = [
            t
            for t in store.tickets.values()
            if (customer_key and t.customer_key == customer_key)
            or (shipment_id and t.shipment_id == shipment_id.strip().upper())
        ]
        return sorted(rows, key=lambda t: t.created_at, reverse=True)

    @server.tool(annotations=READ_ONLY)
    def search_policies(query: str, limit: int = 3) -> list[PolicyHit]:
        """Search ShipFast's current customer-facing policies. Each hit has a `uri`; read
        the full document as a resource when you need more than the section."""
        hits = search_sections(store.current_public_policies(), query, max(1, min(limit, 10)))
        return [
            PolicyHit(
                uri=f"kb://policies/{p.doc_id}",
                title=p.title,
                section=heading,
                text=block.split("\n", 1)[-1].strip(),
                effective=p.effective,
            )
            for _, p, heading, block in hits
        ]

    @server.resource("kb://policies", mime_type="application/json")
    def policy_index() -> str:
        """Every current customer-facing policy: id, title and effective date."""
        return json.dumps(
            [
                {"uri": f"kb://policies/{p.doc_id}", "title": p.title, "effective": p.effective}
                for p in sorted(store.current_public_policies(), key=lambda p: p.doc_id)
            ],
            indent=1,
        )

    @server.resource("kb://policies/{doc_id}", mime_type="text/markdown")
    def policy(doc_id: str) -> str:
        """The full text of one customer-facing policy."""
        # TODO 4: only public, current documents; anything else is "not found"
        raise NotImplementedError("TODO 4")

    @server.prompt()
    def draft_reply(ticket_id: str) -> list[UserMessage]:
        """Draft a reply to a support ticket, with the customer and shipment facts attached."""
        # TODO 5: the ticket, its customer, the shipment it mentions (if any), instructions
        raise NotImplementedError("TODO 5")

    @server.prompt()
    def customer_brief(customer_key: str) -> list[UserMessage]:
        """Prepare a one-paragraph brief on a customer before a call."""
        return [
            UserMessage(
                f"Prepare a brief on customer {customer_key} for an account manager's call. Use "
                "get_shipment, list_shipments and tickets_for. Cover open and late shipments, "
                "open tickets, and anything that needs an apology. One paragraph."
            )
        ]

    return server


def main() -> None:
    build_server(Store.load()).run()  # stdio: the client launches us as a subprocess


if __name__ == "__main__":
    main()
