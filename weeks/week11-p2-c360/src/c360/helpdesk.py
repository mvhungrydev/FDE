"""A stand-in for ShipFast's helpdesk API, so the pipeline has something real to call.

GET /v1/tickets?updated_since=<ISO>&page_token=<cursor>&limit=<n>
Authorization: Bearer <api key>

-> {"items": [...], "next_page_token": "..." | null}

Tickets come back ordered by (updated_at, ticket_id). Like many real APIs it
sometimes answers 503, and relay's retries are what get you through.
"""

from __future__ import annotations

import base64
import json
import random
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Query


class TicketStore:
    def __init__(self, tickets: list[dict[str, Any]]) -> None:
        self.tickets = sorted(tickets, key=lambda t: (t["updated_at"], t["ticket_id"]))

    @classmethod
    def from_file(cls, path: str | Path) -> TicketStore:
        return cls(json.loads(Path(path).read_text()))

    def upsert(self, ticket: dict[str, Any]) -> None:
        """Change or add a ticket, as an agent working in the helpdesk would."""
        others = [t for t in self.tickets if t["ticket_id"] != ticket["ticket_id"]]
        self.tickets = sorted([*others, ticket], key=lambda t: (t["updated_at"], t["ticket_id"]))

    def page(self, updated_since: str | None, page_token: str | None, limit: int) -> dict:
        rows = [t for t in self.tickets if updated_since is None or t["updated_at"] > updated_since]
        start = int(base64.urlsafe_b64decode(page_token).decode()) if page_token else 0
        chunk = rows[start : start + limit]
        end = start + len(chunk)
        token = base64.urlsafe_b64encode(str(end).encode()).decode() if end < len(rows) else None
        return {"items": chunk, "next_page_token": token}


def transport(
    store: TicketStore, api_key: str, *, fail_rate: float = 0.0, seed: int = 0
) -> httpx.MockTransport:
    """The same API as an in-process httpx transport: for tests, no server needed."""
    rng = random.Random(seed)

    def handle(request: httpx.Request) -> httpx.Response:
        if request.headers.get("Authorization") != f"Bearer {api_key}":
            return httpx.Response(401, json={"error": "invalid api key"})
        if request.url.path != "/v1/tickets":
            return httpx.Response(404, json={"error": "not found"})
        if rng.random() < fail_rate:
            return httpx.Response(503, json={"error": "try again"})
        q = request.url.params
        limit = min(int(q.get("limit", "100")), 500)
        return httpx.Response(
            200, json=store.page(q.get("updated_since"), q.get("page_token"), limit)
        )

    return httpx.MockTransport(handle)


def create_app(store: TicketStore, api_key: str, *, fail_rate: float = 0.0) -> FastAPI:
    """The same API over HTTP: `uv run uvicorn tools.helpdesk_server:app --port 8070`."""
    app = FastAPI(title="ShipFast helpdesk (mock)")
    rng = random.Random()

    @app.get("/v1/tickets")
    def list_tickets(
        authorization: str = Header(default=""),
        updated_since: str | None = None,
        page_token: str | None = None,
        limit: int = Query(default=100, le=500),
    ) -> dict:
        if authorization != f"Bearer {api_key}":
            raise HTTPException(401, "invalid api key")
        if rng.random() < fail_rate:
            raise HTTPException(503, "try again")
        return store.page(updated_since, page_token, limit)

    return app
