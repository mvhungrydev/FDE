"""A fake Claude API for tests: real response shapes, scripted answers, no network.

The SDK parses everything this returns with its own models, so if a shape here
were wrong, the tests would fail. It is still a fake: it proves your code handles
the API's formats, not that the real model behaves well (that's what evals are for).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import anthropic
import httpx2

from llmdesk.client import make_client


def usage(inp: int = 100, out: int = 10, cache_write: int = 0, cache_read: int = 0) -> dict:
    return {
        "input_tokens": inp,
        "output_tokens": out,
        "cache_creation_input_tokens": cache_write,
        "cache_read_input_tokens": cache_read,
    }


def message(
    content: list[dict],
    *,
    stop: str = "end_turn",
    model: str = "claude-haiku-5-5",
    use: dict | None = None,
) -> dict:
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": use or usage(),
    }


def text(t: str) -> dict:
    return {"type": "text", "text": t}


def thinking(signature: str = "sig-abc") -> dict:
    # With thinking display omitted, the API returns the signature but no thinking text.
    return {"type": "thinking", "thinking": "", "signature": signature}


def tool_use(name: str, inp: dict, id_: str = "toolu_1") -> dict:
    return {"type": "tool_use", "id": id_, "name": name, "input": inp}


def sse(msg: dict) -> str:
    """Turn a finished message into the event stream the API would have sent."""
    start = {**msg, "content": [], "usage": {**msg["usage"], "output_tokens": 1}}
    events: list[dict] = [{"type": "message_start", "message": start}]
    for i, block in enumerate(msg["content"]):
        if block["type"] == "text":
            events.append(
                {
                    "type": "content_block_start",
                    "index": i,
                    "content_block": {"type": "text", "text": ""},
                }
            )
            words = block["text"].split(" ")
            for n, word in enumerate(words):
                piece = word if n == len(words) - 1 else word + " "
                events.append(
                    {
                        "type": "content_block_delta",
                        "index": i,
                        "delta": {"type": "text_delta", "text": piece},
                    }
                )
        else:
            events.append({"type": "content_block_start", "index": i, "content_block": block})
        events.append({"type": "content_block_stop", "index": i})
    events.append(
        {
            "type": "message_delta",
            "delta": {"stop_reason": msg["stop_reason"], "stop_sequence": None},
            "usage": {"output_tokens": msg["usage"]["output_tokens"]},
        }
    )
    events.append({"type": "message_stop"})
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


class FakeClaude:
    """Answers each POST /v1/messages with the next scripted reply (or a responder)."""

    def __init__(self, *replies: dict | int, responder: Callable[[dict], dict] | None = None):
        self.replies = list(replies)
        self.responder = responder
        self.requests: list[dict] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if request.url.path.endswith("/count_tokens"):
            return httpx2.Response(200, json={"input_tokens": len(json.dumps(body)) // 4})
        reply = self.responder(body) if self.responder else self.replies.pop(0)
        if isinstance(reply, int):  # a scripted HTTP error
            kind = {429: "rate_limit_error", 529: "overloaded_error"}.get(reply, "api_error")
            return httpx2.Response(
                reply,
                json={"type": "error", "error": {"type": kind, "message": kind}},
                headers={"retry-after": "0"},
            )
        if body.get("stream"):
            return httpx2.Response(
                200, text=sse(reply), headers={"content-type": "text/event-stream"}
            )
        return httpx2.Response(200, json=reply)

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def client(self, **kwargs: Any) -> anthropic.Anthropic:
        return make_client(
            http_client=httpx2.Client(transport=self.transport()),
            base_url="http://fake.test",
            **kwargs,
        )


KEYWORDS = [
    ("damage", ("damag", "crushed", "cracked", "shattered", "scratched", "dented")),
    ("late", ("late", "promised", "not here", "hasn't arrived")),
    ("billing", ("invoice", "charge", "billing", "credit")),
    ("address", ("address", "redirect", "suite", "entrance")),
    ("pickup", ("pickup", "collection", "pick up")),
    ("tracking", ("where", "status", "tracking", "dónde")),
]


def keyword_classifier(body: dict) -> dict:
    """A crude stand-in 'model': keyword rules, so eval plumbing has something to score."""
    ticket = body["messages"][-1]["content"].lower()
    topic = next((t for t, words in KEYWORDS if any(w in ticket for w in words)), "tracking")
    priority = "urgent" if any(w in ticket for w in ("today", "now", "!!", "urgent")) else "normal"
    return message([text(f"topic: {topic}\npriority: {priority}")], use=usage(180, 9))
