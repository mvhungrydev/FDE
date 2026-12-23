"""Serve shipfast-mcp over Streamable HTTP, as an OAuth-protected resource.

    SHIPFAST_ISSUER=https://login.example.com/ \
    SHIPFAST_RESOURCE_URL=https://mcp.shipfast.example/mcp \
    SHIPFAST_JWKS_URL=https://login.example.com/.well-known/jwks.json \
    uv run shipfast-mcp-http

For local development, `python tools/dev_tokens.py` makes a key pair and tokens, and
SHIPFAST_JWKS_FILE points at its public keys instead of a JWKS URL.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import uvicorn
from mcp.server.auth.settings import AuthSettings
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from shipfast_mcp.access import READ, WRITE
from shipfast_mcp.audit import AuditLog
from shipfast_mcp.auth import JwtVerifier, KeyLoader, jwks_file_loader, jwks_url_loader
from shipfast_mcp.ratelimit import RateLimiter
from shipfast_mcp.server import build_server
from shipfast_mcp.store import Store


@dataclass(frozen=True)
class HttpSettings:
    issuer: str
    resource_url: str  # the canonical URL clients use, ending in /mcp
    load_keys: KeyLoader
    audit_path: Path | None = None
    state_keys: tuple[str, ...] = ()  # shared by every instance; first seals, all unseal

    @classmethod
    def from_env(cls) -> HttpSettings:
        keys = (
            jwks_file_loader(os.environ["SHIPFAST_JWKS_FILE"])
            if "SHIPFAST_JWKS_FILE" in os.environ
            else jwks_url_loader(os.environ["SHIPFAST_JWKS_URL"])
        )
        audit = os.environ.get("SHIPFAST_AUDIT_LOG")
        state = tuple(k for k in os.environ.get("SHIPFAST_STATE_KEYS", "").split(",") if k)
        return cls(
            issuer=os.environ["SHIPFAST_ISSUER"],
            resource_url=os.environ["SHIPFAST_RESOURCE_URL"],
            load_keys=keys,
            audit_path=Path(audit) if audit else None,
            state_keys=state,
        )


def make_app(
    store: Store,
    settings: HttpSettings,
    *,
    audit: AuditLog | None = None,
    limiter: RateLimiter | None = None,
) -> Starlette:
    verifier = JwtVerifier(
        issuer=settings.issuer, audience=settings.resource_url, load_keys=settings.load_keys
    )
    server = build_server(
        store,
        audit=audit or AuditLog(settings.audit_path),
        limiter=limiter,
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url=settings.issuer,
            resource_server_url=settings.resource_url,
            required_scopes=[READ],
            scopes_supported=[READ, WRITE],
            validate_token_resource=True,
        ),
        state_keys=list(settings.state_keys) or None,
    )
    app = server.streamable_http_app()

    async def healthz(_: Request) -> JSONResponse:  # for the load balancer; no auth
        return JSONResponse({"ok": True, "shipments": len(store.shipments)})

    app.router.routes.append(Route("/healthz", healthz))
    return app


def main() -> None:
    settings = HttpSettings.from_env()
    uvicorn.run(
        make_app(Store.load(), settings),
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8000")),
        proxy_headers=True,
    )


if __name__ == "__main__":
    main()
