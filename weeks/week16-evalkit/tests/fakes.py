"""A fake Claude for evalkit: judges that agree with the human labels, or are biased."""

from __future__ import annotations

import json
import re
from pathlib import Path

import anthropic
import httpx2
from llmdesk.client import make_client

from evalkit.data import load_rows

REPO = Path(__file__).resolve().parents[1]
ROWS = load_rows(REPO / "data" / "answers.jsonl")
BY_ANSWER = {(r.question, r.answer): r for r in ROWS}


def message(obj: dict) -> dict:
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": json.dumps(obj)}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {
            "input_tokens": 900,
            "output_tokens": 60,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
        },
    }


def _tag(text: str, tag: str) -> str:
    return re.search(rf"<{tag}>(.*?)</{tag}>", text, re.DOTALL).group(1).strip()


def oracle_judge(body: dict) -> dict:
    """Grades exactly as the human labeller did."""
    prompt = body["messages"][0]["content"]
    row = BY_ANSWER[(_tag(prompt, "question"), _tag(prompt, "answer_to_grade"))]
    return message({"reasoning": "matches the label", **row.human})


def lenient_judge(body: dict) -> dict:
    """Calls everything correct and faithful: the lazy judge kappa exposes."""
    return message({"reasoning": "looks fine", "correct": "correct", "faithful": True})


def first_position_judge(body: dict) -> dict:
    return message({"reasoning": "the first one", "better": "first"})


def longer_answer_judge(body: dict) -> dict:
    prompt = body["messages"][0]["content"]
    first, second = _tag(prompt, "first_answer"), _tag(prompt, "second_answer")
    return message(
        {"reasoning": "more detail", "better": "first" if len(first) >= len(second) else "second"}
    )


class FakeClaude:
    def __init__(self, responder) -> None:
        self.responder, self.requests = responder, []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        return httpx2.Response(200, json=self.responder(body))

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def client(self) -> anthropic.Anthropic:
        return make_client(
            http_client=httpx2.Client(transport=self.transport()), base_url="http://fake.test"
        )
