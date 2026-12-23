"""A pretend identity provider for tests: an RSA key, its JWKS, and tokens on demand."""

from __future__ import annotations

import json
import time
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = "https://login.shipfast.test/"


class TestIdP:
    __test__ = False  # not a pytest test class

    def __init__(self, kid: str = "key-1") -> None:
        self.kid = kid
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.loads = 0

    def jwks(self) -> dict[str, Any]:
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        return {"keys": [public | {"kid": self.kid, "use": "sig", "alg": "RS256"}]}

    def mint(
        self,
        audience: str,
        sub: str = "dana",
        scope: str = "shipfast.read",
        lifetime: int = 300,
        issuer: str = ISSUER,
        kid: str | None = None,
        **claims: Any,
    ) -> str:
        now = int(time.time())
        body = (
            {
                "iss": issuer,
                "sub": sub,
                "aud": audience,
                "iat": now,
                "exp": now + lifetime,
                "azp": "test-client",
            }
            | ({"scope": scope} if scope is not None else {})
            | claims
        )
        return jwt.encode(body, self.key, algorithm="RS256", headers={"kid": kid or self.kid})
