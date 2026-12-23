"""A fake Claude API for docex tests: real response shapes, scripted or oracle answers."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anthropic
import httpx2
from llmdesk.client import make_client

LABELS = Path(__file__).resolve().parents[1] / "data" / "labels"


def message(
    text: str,
    *,
    stop: str = "end_turn",
    model: str = "claude-haiku-5-5",
    inp: int = 900,
    out: int = 300,
) -> dict:
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [{"type": "text", "text": text}] if text else [],
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {
            "input_tokens": inp,
            "output_tokens": out,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
        },
    }


def doc_name(body: dict) -> str:
    first = body["messages"][0]["content"]
    blob = json.dumps(first)
    match = re.search(r'<document name=\\"([^\\]+)\\"', blob) or re.search(
        r'"title": "([^"]+)"', blob
    )
    return match.group(1) if match else ""


def label_for(doc: str) -> dict:
    return json.loads((LABELS / f"{Path(doc).stem}.json").read_text())


def oracle(body: dict) -> dict:
    """Answers with the hand-made label: a 'perfect model', for testing the plumbing."""
    expected = label_for(doc_name(body))["expected"]
    return message(json.dumps(expected), model=body["model"])


class FakeClaude:
    def __init__(self, *replies: dict, responder: Callable[[dict], dict] | None = None):
        self.replies = list(replies)
        self.responder = responder
        self.requests: list[dict] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        reply = self.replies.pop(0) if self.replies else self.responder(body)
        return httpx2.Response(200, json=reply)

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def client(self, **kwargs: Any) -> anthropic.Anthropic:
        return make_client(
            http_client=httpx2.Client(transport=self.transport()),
            base_url="http://fake.test",
            **kwargs,
        )
