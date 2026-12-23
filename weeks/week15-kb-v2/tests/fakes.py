"""Fakes for tests: a Voyage client and a Claude API that cites like the real one."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anthropic
import httpx2
from llmdesk.client import make_client

from kb.answer import NO_ANSWER
from kb.embed import HashEmbedder

REPO = Path(__file__).resolve().parents[1]


@dataclass
class _Result:
    embeddings: list[list[float]]
    total_tokens: int


class FakeVoyage:
    """Same embed() signature as voyageai.Client; vectors come from HashEmbedder."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.hasher = HashEmbedder(dim=256)

    def embed(
        self,
        texts,
        model=None,
        input_type=None,
        truncation=True,
        output_dtype=None,
        output_dimension=None,
    ):
        self.calls.append(
            {"n": len(texts), "model": model, "input_type": input_type, "dim": output_dimension}
        )
        vectors = self.hasher.embed_documents(texts)
        return _Result([list(map(float, v)) for v in vectors], sum(len(t) // 4 for t in texts))


def message(content: list[dict], model: str = "claude-haiku-5-5") -> dict:
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {
            "input_tokens": 1200,
            "output_tokens": 80,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
        },
    }


def citing_responder(body: dict) -> dict:
    """Cites the first paragraph of the first search result, unless the question is one
    of the labelled unanswerable ones, where it abstains."""
    content = body["messages"][0]["content"]
    results = [b for b in content if b["type"] == "search_result"]
    question = content[-1]["text"]
    if any(w in question for w in ("Alaska", "stock price", "bitcoin")):
        return message([{"type": "text", "text": NO_ANSWER}])
    first = results[0]
    cite = {
        "type": "search_result_location",
        "cited_text": first["content"][0]["text"],
        "source": first["source"],
        "title": first["title"],
        "search_result_index": 0,
        "start_block_index": 0,
        "end_block_index": 1,
    }
    return message(
        [
            {"type": "text", "text": "Based on the policy: "},
            {"type": "text", "text": "here is the answer.", "citations": [cite]},
            {"type": "text", "text": " Again.", "citations": [cite]},
        ]
    )


class FakeClaude:
    def __init__(self, responder=citing_responder) -> None:
        self.responder = responder
        self.requests: list[dict] = []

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


def json_message(obj: Any, stop: str = "end_turn") -> dict:
    reply = message([{"type": "text", "text": json.dumps(obj)}] if stop == "end_turn" else [])
    reply["stop_reason"] = stop
    return reply


@dataclass
class _Ranked:
    index: int
    relevance_score: float
    document: str


@dataclass
class _Reranking:
    results: list[_Ranked]
    total_tokens: int


class FakeVoyageReranker:
    """voyageai.Client.rerank's shape; 'relevance' = how many query words a doc contains."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def rerank(self, query, documents, model, top_k=None, truncation=True):
        self.calls.append({"n": len(documents), "model": model, "top_k": top_k})
        words = set(query.lower().split())
        scored = sorted(
            (
                (sum(w in d.lower() for w in words) / max(len(words), 1), i, d)
                for i, d in enumerate(documents)
            ),
            key=lambda t: (-t[0], t[1]),
        )
        return _Reranking([_Ranked(i, s, d) for s, i, d in scored[:top_k]], 100)
