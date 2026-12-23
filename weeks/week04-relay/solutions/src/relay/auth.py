"""OAuth 2.0 client-credentials tokens, fetched once and reused until they expire."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import httpx

from relay.errors import AuthError


class TokenProvider(Protocol):
    """Anything that can hand out a bearer token and forget it on request."""

    def token(self) -> str: ...

    def invalidate(self) -> None: ...


@dataclass(frozen=True)
class Token:
    value: str
    expires_at: float  # in the same units as the provider's clock


class ClientCredentials:
    """Fetches a token with a client id and secret, and caches it.

    The token is refreshed `skew` seconds before it expires, so a request
    never sets off with a token that dies on the way.
    """

    def __init__(
        self,
        token_url: str,
        client_id: str,
        client_secret: str,
        http: httpx.Client,
        *,
        scope: str | None = None,
        clock: Callable[[], float] = time.monotonic,
        skew: float = 30.0,
    ) -> None:
        self._token_url = token_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._http = http
        self._scope = scope
        self._clock = clock
        self._skew = skew
        self._token: Token | None = None

    def token(self) -> str:
        """Return a valid token, fetching a new one only when needed."""
        if self._token is None or self._clock() >= self._token.expires_at - self._skew:
            self._token = self._fetch()
        return self._token.value

    def invalidate(self) -> None:
        """Forget the cached token, e.g. after the API answered 401."""
        self._token = None

    def _fetch(self) -> Token:
        data = {"grant_type": "client_credentials"}
        if self._scope:
            data["scope"] = self._scope
        response = self._http.post(
            self._token_url,
            data=data,
            auth=(self._client_id, self._client_secret),
            timeout=10,
        )
        if response.status_code in (400, 401):
            raise AuthError(
                "token request was rejected: check the client id and secret",
                status=response.status_code,
                url=self._token_url,
            )
        response.raise_for_status()
        body = response.json()
        expires_in = float(body.get("expires_in", 3600))
        return Token(value=body["access_token"], expires_at=self._clock() + expires_in)
