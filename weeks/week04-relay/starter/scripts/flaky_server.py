"""A deliberately unreliable API to point relay at. Standard library only.

    uv run python scripts/flaky_server.py --failure-rate 0.3 --token-ttl 20

Endpoints:
  POST /oauth/token       client credentials (id "demo", secret "s3cret"), short-lived tokens
  GET  /v1/customers      250 customers, 40 per page, cursor in next_page_token

Misbehaviour, chosen at random per request at --failure-rate:
  429 with Retry-After: 1, 503, 500, or a 3-second stall (longer than a short timeout)
"""

import argparse
import base64
import json
import random
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

CUSTOMERS = [
    {"id": n, "name": f"Customer {n}", "city": random.choice(["Dallas", "Austin", "Houston"])}
    for n in range(1, 251)
]
PAGE_SIZE = 40
CLIENT_ID, CLIENT_SECRET = "demo", "s3cret"
tokens: dict[str, float] = {}  # token -> expiry time


class Handler(BaseHTTPRequestHandler):
    failure_rate = 0.3
    token_ttl = 20

    def do_POST(self) -> None:
        if self.path != "/oauth/token":
            return self._reply(404, {"error": "not_found"})
        expected = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
        if self.headers.get("Authorization") != f"Basic {expected}":
            return self._reply(401, {"error": "invalid_client"})
        token = secrets.token_hex(8)
        tokens[token] = time.monotonic() + self.token_ttl
        self._reply(
            200, {"access_token": token, "token_type": "Bearer", "expires_in": self.token_ttl}
        )

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path != "/v1/customers":
            return self._reply(404, {"error": "not_found"})
        token = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if tokens.get(token, 0) < time.monotonic():
            return self._reply(401, {"error": "invalid_token"})
        if random.random() < self.failure_rate:
            return self._misbehave()
        start = int(parse_qs(url.query).get("page_token", ["0"])[0])
        items = CUSTOMERS[start : start + PAGE_SIZE]
        body = {"items": items}
        if start + PAGE_SIZE < len(CUSTOMERS):
            body["next_page_token"] = str(start + PAGE_SIZE)
        self._reply(200, body)

    def _misbehave(self) -> None:
        kind = random.choice(["429", "503", "500", "stall"])
        if kind == "429":
            return self._reply(429, {"error": "slow_down"}, {"Retry-After": "1"})
        if kind == "stall":
            time.sleep(3)
            return self._reply(200, {"items": [], "note": "too late"})
        self._reply(int(kind), {"error": "oops"})

    def _reply(self, status: int, body: dict, headers: dict | None = None) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"  server: {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--failure-rate", type=float, default=0.3)
    parser.add_argument("--token-ttl", type=int, default=20)
    args = parser.parse_args()
    Handler.failure_rate = args.failure_rate
    Handler.token_ttl = args.token_ttl
    print(f"Flaky API on http://127.0.0.1:{args.port} (failure rate {args.failure_rate:.0%})")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
