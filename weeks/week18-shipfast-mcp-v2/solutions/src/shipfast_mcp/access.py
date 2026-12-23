"""Who is calling, and what they may see and do.

Two kinds of people use the server over HTTP:
- ShipFast staff, in the IdP group `ShipFast-Ops`: every customer.
- A customer's own staff, whose token carries `shipfast_customer: CRM-xxxxx`: that customer only.
Anyone else sees nothing. Scopes say what kind of call is allowed:
`shipfast.read` for everything read-only, `shipfast.write` for actions.

Over stdio there is no token: the person who launched the server is a local operator,
and the specification says stdio servers take credentials from their environment.
"""

from __future__ import annotations

from dataclasses import dataclass

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver.exceptions import ToolError

READ, WRITE = "shipfast.read", "shipfast.write"
OPS_GROUP = "ShipFast-Ops"
ALL = None  # customers=None means every customer


@dataclass(frozen=True)
class Caller:
    subject: str
    client_id: str
    scopes: frozenset[str]
    customers: frozenset[str] | None  # None = all customers

    @classmethod
    def local(cls) -> Caller:
        return cls("local-operator", "stdio", frozenset({READ, WRITE}), ALL)

    def can_see(self, customer_key: str) -> bool:
        return self.customers is None or customer_key in self.customers

    def require(self, scope: str) -> None:
        if scope not in self.scopes:
            raise ToolError(
                f"this needs the {scope} permission, which your sign-in does not "
                "include; ask your administrator"
            )


def caller_from_claims(subject: str, client_id: str, scopes: list[str], claims: dict) -> Caller:
    groups = claims.get("groups") or []
    if OPS_GROUP in groups:
        customers = ALL
    elif isinstance(claims.get("shipfast_customer"), str):
        customers = frozenset({claims["shipfast_customer"]})
    else:
        customers = frozenset()
    return Caller(subject, client_id, frozenset(scopes), customers)


def current_caller() -> Caller:
    """The caller of the request being handled: from its token, or local over stdio."""
    token = get_access_token()
    if token is None:
        return Caller.local()
    return caller_from_claims(
        token.subject or "unknown", token.client_id, token.scopes, token.claims or {}
    )
