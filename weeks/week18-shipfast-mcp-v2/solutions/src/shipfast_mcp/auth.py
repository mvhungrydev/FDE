"""Verify OAuth access tokens: the MCP server is an OAuth 2.1 resource server.

The identity provider (Entra ID, Okta, Auth0, Keycloak...) signs JWT access tokens and
publishes its public keys as a JWKS. We check every token locally: signature, issuer,
expiry, and that it was issued *for this server* (the audience is our canonical URL,
RFC 8707). A token for some other API must be refused, even if it is otherwise valid.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx2
import jwt
from mcp.server.auth.provider import AccessToken

log = logging.getLogger(__name__)
ALLOWED_ALGORITHMS = ["RS256"]

KeyLoader = Callable[[], dict[str, Any]]  # returns {kid: public key}


def keys_from_jwks(jwks: dict[str, Any]) -> dict[str, Any]:
    return {
        k["kid"]: jwt.PyJWK(k).key
        for k in jwks.get("keys", [])
        if k.get("use", "sig") == "sig" and "kid" in k
    }


def jwks_url_loader(url: str) -> KeyLoader:
    def load() -> dict[str, Any]:
        response = httpx2.get(url, timeout=5)
        response.raise_for_status()
        return keys_from_jwks(response.json())

    return load


def jwks_file_loader(path: str | Path) -> KeyLoader:
    return lambda: keys_from_jwks(json.loads(Path(path).read_text()))


def scopes_of(claims: dict[str, Any]) -> list[str]:
    """OAuth puts scopes in `scope` (space-separated); Entra ID uses `scp`. Some IdPs
    send a list."""
    raw = claims.get("scope", claims.get("scp", ""))
    return raw.split() if isinstance(raw, str) else list(raw)


@dataclass
class JwtVerifier:
    """The SDK's TokenVerifier: return an AccessToken for a good token, None otherwise."""

    issuer: str
    audience: str  # our canonical URL, e.g. https://mcp.shipfast.example/mcp
    load_keys: KeyLoader
    leeway: int = 30
    min_refresh_seconds: float = 60
    clock: Callable[[], float] = time.monotonic
    _keys: dict[str, Any] = field(default_factory=dict, init=False)
    _loaded_at: float | None = field(default=None, init=False)

    def _key_for(self, kid: str) -> Any | None:
        now = self.clock()
        stale = self._loaded_at is None or now - self._loaded_at >= self.min_refresh_seconds
        if kid not in self._keys and stale:
            self._keys = self.load_keys()
            self._loaded_at = now
        return self._keys.get(kid)

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            return None
        if header.get("alg") not in ALLOWED_ALGORITHMS:
            return None
        key = self._key_for(header.get("kid", ""))
        if key is None:
            return None
        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=ALLOWED_ALGORITHMS,
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as exc:
            log.info("token refused: %s", exc)
            return None
        return AccessToken(
            token=token,
            client_id=claims.get("azp") or claims.get("client_id") or "unknown",
            scopes=scopes_of(claims),
            subject=claims["sub"],
            resource=self.audience,
            expires_at=claims["exp"],
            claims=claims,
        )
