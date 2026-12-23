"""The ShipFast MCP server, Week 18: per-caller access, one confirmed action, audit, limits.

Over stdio (`uv run shipfast-mcp`) the caller is the local operator. Over HTTP
(`uv run shipfast-mcp-http`, see http.py) every request carries an OAuth token, and each
tool sees only the customers that token allows.
"""

import base64
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime  # noqa: F401 - used in TODO 8
from typing import Annotated, Any, Literal

from mcp import MCPError
from mcp.server.auth.provider import TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import (
    AcceptedElicitation,  # noqa: F401 - used in TODO 8
    Elicit,
    ElicitationResult,
    MCPServer,
    RequestStateSecurity,
    Resolve,
    UserMessage,
)
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from mcp.types import INVALID_PARAMS, ToolAnnotations
from pydantic import BaseModel, Field

from shipfast_mcp.access import READ, WRITE, Caller, current_caller  # noqa: F401 - TODO 7
from shipfast_mcp.audit import AuditLog, Record
from shipfast_mcp.ratelimit import RateLimiter
from shipfast_mcp.store import Customer, Shipment, Store, Ticket, search_sections

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
HOLD = ToolAnnotations(
    read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=True
)
SHIPMENT_ID = re.compile(r"^SH-\d{7}$")
HOLDABLE = {"in_transit", "exception"}
Status = Literal["in_transit", "exception", "on_hold", "delivered", "cancelled"]

INSTRUCTIONS = """ShipFast is a Texas logistics company. Use these tools to look up customers,
shipments and support tickets, and search ShipFast's customer-facing policies.
Shipment ids look like SH-0007147; customer keys look like CRM-00579.
Prefer find_customers before guessing a customer key. hold_shipment stops a shipment at
the next depot: only use it when the user asks, and the user will be asked to confirm."""


class ShipmentPage(BaseModel):
    items: list[Shipment]
    next_cursor: str | None


class PolicyHit(BaseModel):
    uri: str
    title: str
    section: str
    text: str
    effective: str


class HoldConfirmation(BaseModel):
    confirm: bool = Field(description="Yes, put this shipment on hold")


class HoldResult(BaseModel):
    held: bool
    shipment_id: str
    message: str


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


def build_server(
    store: Store,
    *,
    audit: AuditLog | None = None,
    limiter: RateLimiter | None = None,
    token_verifier: TokenVerifier | None = None,
    auth: AuthSettings | None = None,
    state_keys: list[str] | None = None,
) -> MCPServer:
    audit = audit or AuditLog()
    limiter = limiter or RateLimiter()
    # requestState (the sealed blob a client echoes back after a confirmation) is encrypted.
    # With no keys, each process makes its own key: fine for stdio or one instance, broken
    # behind a load balancer, where the retry can reach a different instance.
    security = RequestStateSecurity(keys=state_keys) if state_keys else None
    server = MCPServer(
        "shipfast",
        title="ShipFast",
        version="0.2.0",
        instructions=INSTRUCTIONS,
        token_verifier=token_verifier,
        auth=auth,
        request_state_security=security,
    )

    @contextmanager
    def guarded(
        tool: str, args: dict[str, Any], scope: str = READ
    ) -> Iterator[tuple[Caller, Record]]:
        """Every tool call: who is it, are they allowed, are they within their limit, audit."""
        caller = current_caller()
        with audit.call(caller, tool, args) as record:
            caller.require(scope)
            limiter.take(caller.subject)
            yield caller, record

    def visible_shipment(caller: Caller, shipment_id: str) -> Shipment:
        sid = shipment_id.strip().upper()
        if not SHIPMENT_ID.match(sid):
            raise ToolError(f"{shipment_id!r} is not a shipment id; they look like SH-0007147")
        shipment = store.shipments.get(sid)
        if shipment is None or not caller.can_see(shipment.customer_key):
            raise ToolError(f"no shipment {sid}")
        return shipment

    def visible_customer(caller: Caller, customer_key: str) -> Customer:
        customer = store.customers.get(customer_key)
        if customer is None or not caller.can_see(customer_key):
            raise ToolError(f"no customer {customer_key}; use find_customers to get the key")
        return customer

    @server.tool(annotations=READ_ONLY)
    def find_customers(query: str, limit: int = 10) -> list[Customer]:
        """Find customers by part of their name or their customer key (CRM-xxxxx).
        Returns at most `limit` customers (1-25), best matches first."""
        with guarded("find_customers", {"query": query, "limit": limit}) as (caller, _):
            q = query.strip().lower()
            if not q:
                raise ToolError("query is empty")
            found = [
                c
                for c in store.customers.values()
                if caller.can_see(c.key) and (q in c.name.lower() or c.key.lower().startswith(q))
            ]
            found.sort(key=lambda c: (not c.key.lower().startswith(q), c.name.lower(), c.key))
            return found[: max(1, min(limit, 25))]

    @server.tool(annotations=READ_ONLY)
    def get_shipment(shipment_id: str) -> Shipment:
        """Look up one shipment by its id (SH- followed by 7 digits): status, carrier,
        origin, destination, promised and delivered dates."""
        with guarded("get_shipment", {"shipment_id": shipment_id}) as (caller, _):
            return visible_shipment(caller, shipment_id)

    @server.tool(annotations=READ_ONLY)
    def list_shipments(
        customer_key: str, status: Status | None = None, limit: int = 20, cursor: str | None = None
    ) -> ShipmentPage:
        """A customer's shipments, newest first, optionally only one status. Results come in
        pages of `limit` (1-50); pass `next_cursor` back as `cursor` for the next page."""
        args = {"customer_key": customer_key, "status": status, "limit": limit}
        with guarded("list_shipments", args) as (caller, _):
            visible_customer(caller, customer_key)
            limit = max(1, min(limit, 50))
            rows = [
                s for s in store.shipments_of(customer_key) if status is None or s.status == status
            ]
            rows.sort(key=lambda s: (s.created_at, s.shipment_id), reverse=True)
            start = decode_cursor(cursor) if cursor else 0
            page = rows[start : start + limit]
            end = start + len(page)
            return ShipmentPage(
                items=page, next_cursor=encode_cursor(end) if end < len(rows) else None
            )

    @server.tool(annotations=READ_ONLY)
    def tickets_for(
        customer_key: str | None = None, shipment_id: str | None = None
    ) -> list[Ticket]:
        """Support tickets for a customer (CRM-xxxxx; use find_customers if you only have a
        name) or about one shipment (SH-xxxxxxx). Give exactly one of the two. Newest first."""
        args = {"customer_key": customer_key, "shipment_id": shipment_id}
        with guarded("tickets_for", args) as (caller, _):
            if (customer_key is None) == (shipment_id is None):
                raise ToolError("give exactly one of customer_key or shipment_id")
            if customer_key is not None:
                visible_customer(caller, customer_key)
                rows = [t for t in store.tickets.values() if t.customer_key == customer_key]
            else:
                sid = visible_shipment(caller, shipment_id or "").shipment_id
                rows = [
                    t
                    for t in store.tickets.values()
                    if t.shipment_id == sid and caller.can_see(t.customer_key)
                ]
            return sorted(rows, key=lambda t: t.created_at, reverse=True)

    @server.tool(annotations=READ_ONLY)
    def search_policies(query: str, limit: int = 3) -> list[PolicyHit]:
        """Search ShipFast's current customer-facing policies. Each hit has a `uri`; read
        the full document as a resource when you need more than the section."""
        with guarded("search_policies", {"query": query, "limit": limit}):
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

    def confirm_hold(shipment_id: str, reason: str) -> Elicit[HoldConfirmation]:
        """Runs before hold_shipment's body: everything that could refuse happens here, so
        nobody is asked to confirm something they are not allowed to do."""
        args = {"shipment_id": shipment_id, "reason": reason}
        with guarded("hold_shipment:check", args, scope=WRITE) as (caller, _):
            shipment = visible_shipment(caller, shipment_id)
            if shipment.status not in HOLDABLE:
                raise ToolError(
                    f"{shipment.shipment_id} is {shipment.status}; only shipments "
                    "in transit or in exception can be held"
                )
            if not reason.strip():
                raise ToolError("give a reason; it goes to the carrier and the customer")
            customer = store.customers[shipment.customer_key]
            return Elicit(
                f"Put {shipment.shipment_id} on hold? {customer.name}, {shipment.origin} to "
                f"{shipment.destination}, now {shipment.status}. The carrier stops it at the "
                f"next depot until someone releases it. Reason: {reason.strip()[:200]}",
                HoldConfirmation,
            )

    @server.tool(annotations=HOLD)
    def hold_shipment(
        shipment_id: str,
        reason: str,
        answer: Annotated[ElicitationResult[HoldConfirmation], Resolve(confirm_hold)],
    ) -> HoldResult:
        """Stop a shipment at the next depot (for example, a wrong address or a customer
        request). Only for shipments in transit or in exception. The user is asked to confirm
        before anything changes."""
        args = {"shipment_id": shipment_id, "reason": reason}
        with guarded("hold_shipment", args, scope=WRITE) as (caller, record):
            if not (isinstance(answer, AcceptedElicitation) and answer.data.confirm):
                record.outcome = "declined"
                return HoldResult(
                    held=False,
                    shipment_id=shipment_id.strip().upper(),
                    message="Not confirmed; nothing changed.",
                )
            shipment = visible_shipment(caller, shipment_id)
            if shipment.status not in HOLDABLE:
                raise ToolError(f"{shipment.shipment_id} is now {shipment.status}; not held")
            store.shipments[shipment.shipment_id] = shipment.model_copy(
                update={"status": "on_hold"}
            )
            store.holds.append(
                {
                    "shipment_id": shipment.shipment_id,
                    "by": caller.subject,
                    "reason": reason.strip(),
                    "at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
            )
            return HoldResult(
                held=True,
                shipment_id=shipment.shipment_id,
                message=f"{shipment.shipment_id} is on hold.",
            )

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
        doc = store.policies.get(doc_id)
        if doc is None or doc.audience != "public" or doc.superseded_by is not None:
            raise ResourceNotFoundError(f"no policy {doc_id}")
        return f"# {doc.title}\n(effective {doc.effective})\n\n{doc.body}"

    @server.prompt()
    def draft_reply(ticket_id: str) -> list[UserMessage]:
        """Draft a reply to a support ticket, with the customer and shipment facts attached."""
        caller = current_caller()
        ticket = store.tickets.get(ticket_id)
        if ticket is None or not caller.can_see(ticket.customer_key):
            raise MCPError(code=INVALID_PARAMS, message=f"no ticket {ticket_id}")
        customer = store.customers[ticket.customer_key]
        facts = [
            f"Customer: {customer.name} ({customer.key}), {customer.tier} tier, {customer.city}"
        ]
        if ticket.shipment_id and ticket.shipment_id in store.shipments:
            s = store.shipments[ticket.shipment_id]
            facts.append(
                f"Shipment {s.shipment_id}: {s.status}, {s.origin} to {s.destination}, "
                f"promised {s.promised_date}, delivered {s.delivered_at or 'not yet'}"
            )
        return [
            UserMessage(
                f"Draft a reply to this support ticket from {ticket.requester_email}.\n\n"
                f'<ticket id="{ticket.ticket_id}" priority="{ticket.priority}">\n'
                f"{ticket.subject}\n</ticket>\n\n" + "\n".join(facts) + "\n\n"
                "Use search_policies for any rule you rely on, and cite it. Never promise a "
                "delivery date. Keep it under 150 words and sign off as ShipFast Support."
            )
        ]

    @server.prompt()
    def customer_brief(customer_key: str) -> list[UserMessage]:
        """Prepare a one-paragraph brief on a customer before a call."""
        if not current_caller().can_see(customer_key):
            raise MCPError(code=INVALID_PARAMS, message=f"no customer {customer_key}")
        return [
            UserMessage(
                f"Prepare a brief on customer {customer_key} for an account manager's call. Use "
                "get_shipment, list_shipments and tickets_for. Cover open and late shipments, "
                "open tickets, and anything that needs an apology. One paragraph."
            )
        ]

    return server


def main() -> None:
    build_server(Store.load()).run()  # stdio: the local operator, audit to stderr


if __name__ == "__main__":
    main()
