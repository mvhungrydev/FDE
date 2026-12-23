"""Retrieve, then answer with citations, or say you don't know.

Retrieved chunks go to Claude as `search_result` content blocks with citations on.
The answer comes back as text blocks, each carrying the exact passages it relied on,
so every claim can be traced to a document and section.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import anthropic
from llmdesk.client import FAST_MODEL, complete
from llmdesk.costs import Ledger

from kb.embed import Embedder
from kb.index import Hit, VectorIndex
from kb.ingest import paragraphs

NO_ANSWER = "I can't find that in ShipFast's documents."

SYSTEM = f"""You answer questions for ShipFast staff and customers using ONLY the search
results provided. Rules:
- Every factual statement must come from a search result, and be cited.
- If the results don't answer the question, reply exactly: "{NO_ANSWER}" and nothing else.
  Do not answer from general knowledge, and do not guess.
- If two results disagree, prefer the one with the later effective date and say so.
- Be brief: two to four sentences. Quote numbers exactly as written."""


@dataclass(frozen=True)
class Citation:
    source: str  # kb://claims-2026#deadlines
    title: str  # Damage and loss claims policy (2026) > Deadlines
    cited_text: str

    @property
    def chunk_id(self) -> str:
        return self.source.removeprefix("kb://")


@dataclass
class Answer:
    question: str
    text: str
    abstained: bool
    hits: list[Hit] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    cost: float = 0.0


def search_result_blocks(hits: list[Hit]) -> list[dict[str, Any]]:
    """One search_result per chunk; one text block per paragraph, because Claude cites
    whole blocks: smaller blocks give more precise citations."""
    return [
        {
            "type": "search_result",
            "source": f"kb://{hit.chunk.id}",
            "title": f"{hit.chunk.header} (effective {hit.chunk.meta.get('effective', '?')})",
            "content": [{"type": "text", "text": p} for p in paragraphs(hit.chunk.text)],
            "citations": {"enabled": True},
        }
        for hit in hits
    ]


def parse_reply(message: Any) -> tuple[str, list[Citation]]:
    """The answer text, and every search-result citation attached to it (no duplicates)."""
    text_parts, citations, seen = [], [], set()
    for block in message.content:
        if block.type != "text":
            continue
        text_parts.append(block.text)
        for cite in block.citations or []:
            if cite.type != "search_result_location":
                continue
            key = (cite.source, cite.start_block_index, cite.end_block_index)
            if key not in seen:
                seen.add(key)
                citations.append(Citation(cite.source, cite.title, cite.cited_text))
    return "".join(text_parts).strip(), citations


def answer_from_hits(
    client: anthropic.Anthropic,
    ledger: Ledger,
    question: str,
    hits: list[Hit],
    *,
    model: str = FAST_MODEL,
) -> Answer:
    """Answer from chunks someone else retrieved (Week 15's Retriever, or a tool)."""
    if not hits:
        return Answer(question, NO_ANSWER, abstained=True)
    request: dict[str, Any] = {
        "model": model,
        "max_tokens": 1000,
        "system": SYSTEM,
        "messages": [
            {
                "role": "user",
                "content": [
                    *search_result_blocks(hits),
                    {"type": "text", "text": f"Question: {question}"},
                ],
            }
        ],
    }
    if "haiku" in model:
        request["thinking"] = {"type": "disabled"}
    reply = complete(client, ledger, purpose="answer", **request)
    text, citations = parse_reply(reply.message)
    abstained = text.startswith(NO_ANSWER)
    return Answer(question, text, abstained, hits, [] if abstained else citations, reply.cost)


def answer(
    client: anthropic.Anthropic,
    ledger: Ledger,
    question: str,
    index: VectorIndex,
    embedder: Embedder,
    *,
    k: int = 5,
    min_score: float | None = None,
    model: str = FAST_MODEL,
) -> Answer:
    hits = index.search(embedder.embed_query(question), k=k)
    if not hits or (min_score is not None and hits[0].score < min_score):
        # Nothing relevant enough: don't pay a model to say so.
        return Answer(question, NO_ANSWER, abstained=True, hits=hits)
    return answer_from_hits(client, ledger, question, hits, model=model)
