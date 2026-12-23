"""Rerankers: look at the question and each candidate together, and re-order.

Embeddings compare a query vector with chunk vectors made separately; a reranker reads
the query and the chunk side by side, which is slower but much sharper. So: retrieve
30 candidates cheaply, rerank them, keep the best 5.
"""

from __future__ import annotations

import json  # noqa: F401 - used in TODO 4
from typing import Any, Protocol

import anthropic
from llmdesk.client import FAST_MODEL, complete
from llmdesk.costs import Ledger

from kb.index import Hit


class Reranker(Protocol):
    name: str

    def rerank(self, query: str, hits: list[Hit], top_k: int) -> list[Hit]: ...


class VoyageReranker:
    """Voyage's rerank-3: a model trained for exactly this. Needs VOYAGE_API_KEY."""

    def __init__(self, model: str = "rerank-3", client: Any = None) -> None:
        if client is None:
            import voyageai

            client = voyageai.Client()
        self.client, self.model, self.name = client, model, model
        self.total_tokens = 0

    def rerank(self, query: str, hits: list[Hit], top_k: int) -> list[Hit]:
        if not hits:
            return []
        result = self.client.rerank(
            query, [h.chunk.embed_text for h in hits], model=self.model, top_k=top_k
        )
        self.total_tokens += result.total_tokens
        return [Hit(hits[r.index].chunk, float(r.relevance_score)) for r in result.results]


RERANK_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "n": {"type": "integer"},
                    "relevance": {"type": "integer", "enum": [0, 1, 2, 3]},
                },
                "required": ["n", "relevance"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["scores"],
    "additionalProperties": False,
}

RERANK_PROMPT = """Rate how well each numbered passage answers the question.
3 = answers it directly; 2 = partly answers it; 1 = same topic, doesn't answer; 0 = unrelated.
Rate every passage.

Question: {question}

{passages}"""


class LLMReranker:
    """Claude as a reranker: one cheap Haiku call scores all candidates at once."""

    name = "llm-haiku"

    def __init__(
        self, client: anthropic.Anthropic, ledger: Ledger, model: str = FAST_MODEL
    ) -> None:
        self.client, self.ledger, self.model = client, ledger, model

    def rerank(self, query: str, hits: list[Hit], top_k: int) -> list[Hit]:
        if not hits:
            return []
        passages = "\n\n".join(
            f"[{n}] {h.chunk.header}\n{h.chunk.text}" for n, h in enumerate(hits, start=1)
        )
        reply = complete(  # noqa: F841 - you parse it in TODO 4
            self.client,
            self.ledger,
            purpose="rerank",
            model=self.model,
            max_tokens=1000,
            thinking={"type": "disabled"},
            output_config={"format": {"type": "json_schema", "schema": RERANK_SCHEMA}},
            messages=[
                {"role": "user", "content": RERANK_PROMPT.format(question=query, passages=passages)}
            ],
        )
        #             sort by relevance, ties keep the original order; return top_k
        relevance = {i: 0 for i in range(1, len(hits) + 1)}
        if reply.message.stop_reason == "end_turn":
            for item in json.loads(reply.text).get("scores", []):
                if item.get("n") in relevance:
                    relevance[item["n"]] = int(item["relevance"])
        order = sorted(relevance, key=lambda n: (-relevance[n], n))
        return [Hit(hits[n - 1].chunk, float(relevance[n])) for n in order][:top_k]
