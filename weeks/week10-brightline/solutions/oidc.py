"""Verify tokens from the customer's identity provider (Entra ID, Okta, Keycloak...).

The IdP publishes its public signing keys as a JWKS document at a URL listed in
{issuer}/.well-known/openid-configuration. We fetch it, cache it, and verify every
token locally: no call to the IdP per request.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx
import jwt

ALLOWED_ALGORITHMS = ["RS256"]


class TokenError(Exception):
    """The token must not be trusted. Answer 401."""


@dataclass(frozen=True)
class OidcConfig:
    issuer: str
    audience: str
    leeway: int = 60  # seconds of clock skew we forgive


def load_jwks(jwks: Mapping[str, Any]) -> dict[str, Any]:
    """Turn a JWKS document into {kid: public key}, keeping signing keys only."""
    keys: dict[str, Any] = {}
    for entry in jwks.get("keys", []):
        if entry.get("use", "sig") != "sig" or "kid" not in entry:
            continue
        keys[entry["kid"]] = jwt.PyJWK(entry).key
    return keys


def fetch_jwks(issuer: str, client: httpx.Client) -> dict[str, Any]:
    """Discovery: read the IdP's metadata, then its keys."""
    meta = client.get(f"{issuer.rstrip('/')}/.well-known/openid-configuration")
    meta.raise_for_status()
    response = client.get(meta.json()["jwks_uri"])
    response.raise_for_status()
    return load_jwks(response.json())


def verify_token(
    token: str,
    keys: Mapping[str, Any],
    config: OidcConfig,
    *,
    nonce: str | None = None,
) -> dict[str, Any]:
    """Return the token's claims if it is genuine, current and meant for us."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise TokenError(f"unreadable token: {exc}") from exc
    if header.get("alg") not in ALLOWED_ALGORITHMS:
        raise TokenError(f"algorithm {header.get('alg')!r} not allowed")
    key = keys.get(header.get("kid", ""))
    if key is None:
        raise TokenError("unknown signing key (kid); refresh the JWKS and retry once")
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=ALLOWED_ALGORITHMS,
            audience=config.audience,
            issuer=config.issuer,
            leeway=config.leeway,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError(str(exc)) from exc
    if nonce is not None and claims.get("nonce") != nonce:
        raise TokenError("nonce mismatch")
    return claims


def roles_from_claims(claims: Mapping[str, Any], role_map: Mapping[str, str]) -> set[str]:
    """Map the IdP's group names to our app roles. Unknown groups grant nothing."""
    groups: Iterable[str] = claims.get("groups") or []
    return {role_map[group] for group in groups if group in role_map}
