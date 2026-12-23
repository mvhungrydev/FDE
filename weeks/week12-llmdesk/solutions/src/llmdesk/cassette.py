"""Record real API responses once; replay them forever, offline and free.

    record:  real request -> real API -> save the response under a key
    replay:  request -> look the key up -> saved response (no network, no key, no cost)

The key is a hash of the request body, so changing the prompt, model or settings
is a cache miss: you can't accidentally test a new prompt against old answers.
Request headers are never stored, so API keys never end up in the file.
"""

from __future__ import annotations

import hashlib  # noqa: F401 - used in TODO 8
import json
from pathlib import Path
from typing import Literal

import httpx2


class CassetteMiss(KeyError):
    """Replay mode met a request it has never seen. Re-record with your API key."""


def request_key(request: httpx2.Request) -> str:
    body = json.loads(request.content or b"{}")
    canonical = json.dumps(
        {"method": request.method, "path": request.url.path, "body": body},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()[:24]


class Cassette(httpx2.BaseTransport):
    def __init__(
        self,
        path: str | Path,
        mode: Literal["record", "replay"] = "replay",
        inner: httpx2.BaseTransport | None = None,
    ) -> None:
        self.path = Path(path)
        self.mode = mode
        self.inner = inner or (httpx2.HTTPTransport() if mode == "record" else None)
        self.entries: dict[str, dict] = (
            json.loads(self.path.read_text()) if self.path.exists() else {}
        )
        self.hits = self.misses = 0

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        key = request_key(request)
        if key in self.entries:
            self.hits += 1
            entry = self.entries[key]
            return httpx2.Response(
                entry["status"],
                headers={"content-type": entry["content_type"]},
                content=entry["body"].encode(),
            )
        if self.mode == "replay":
            self.misses += 1
            raise CassetteMiss(
                f"no recording for {request.url.path} (key {key}); "
                f"run again with --record and an API key"
            )
        response = self.inner.handle_request(request)
        body = response.read().decode()
        if response.status_code < 400:  # never record failures as if they were answers
            self.entries[key] = {
                "status": response.status_code,
                "content_type": response.headers.get("content-type", ""),
                "body": body,
            }
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.entries, indent=1, sort_keys=True))
        return httpx2.Response(
            response.status_code, headers=response.headers, content=body.encode()
        )
