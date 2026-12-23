"""A local stand-in for your identity provider, for trying the HTTP server by hand.

    python tools/dev_tokens.py            # makes .dev/ keys once, prints env + tokens

Never use these keys anywhere but your laptop.
"""

import json
import sys
import time
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

DEV = Path(".dev")
ISSUER = "https://dev-idp.shipfast.local/"
RESOURCE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/mcp"
PEOPLE = {
    "dana": {"scope": "shipfast.read shipfast.write", "groups": ["ShipFast-Ops"]},
    "ray": {"scope": "shipfast.read", "groups": ["ShipFast-Ops"]},
    "mia": {"scope": "shipfast.read", "shipfast_customer": "CRM-00566"},
}

DEV.mkdir(exist_ok=True)
pem = DEV / "private.pem"
if not pem.exists():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
key = serialization.load_pem_private_key(pem.read_bytes(), password=None)
public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
(DEV / "jwks.json").write_text(
    json.dumps({"keys": [public | {"kid": "dev-1", "use": "sig", "alg": "RS256"}]})
)

print(f"export SHIPFAST_ISSUER={ISSUER}")
print(f"export SHIPFAST_RESOURCE_URL={RESOURCE}")
print(f"export SHIPFAST_JWKS_FILE={DEV / 'jwks.json'}")
now = int(time.time())
for sub, claims in PEOPLE.items():
    token = jwt.encode(
        {
            "iss": ISSUER,
            "sub": sub,
            "aud": RESOURCE,
            "iat": now,
            "exp": now + 8 * 3600,
            "azp": "dev-cli",
        }
        | claims,
        key,
        algorithm="RS256",
        headers={"kid": "dev-1"},
    )
    print(f"# {sub}: {claims}\nexport TOKEN_{sub.upper()}={token}")
