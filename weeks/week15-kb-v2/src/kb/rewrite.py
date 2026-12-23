"""Query rewriting: search with the company's words, not just the customer's.

"We found broken stuff after the driver left" shares few words with "concealed damage
must be reported within 5 calendar days". One cheap Haiku call writes up to two
alternative queries; we search with all of them and fuse the results.
"""

from __future__ import annotations

import json

import anthropic
from llmdesk.client import FAST_MODEL, complete
from llmdesk.costs import Ledger

SCHEMA = {
    "type": "object",
    "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
    "required": ["queries"],
    "additionalProperties": False,
}

PROMPT = """Write up to 2 short search queries that would find the answer to this question
in a logistics company's policy documents. Use the terms such documents use (for
example "concealed damage", "redirect", "accessorial", "liability limit"). Do not answer.

Question: {question}"""


def rewrite_queries(
    client: anthropic.Anthropic,
    ledger: Ledger,
    question: str,
    *,
    max_extra: int = 2,
    model: str = FAST_MODEL,
) -> list[str]:
    reply = complete(
        client,
        ledger,
        purpose="rewrite",
        model=model,
        max_tokens=300,
        thinking={"type": "disabled"},
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": PROMPT.format(question=question)}],
    )
    if reply.message.stop_reason != "end_turn":
        return [question]  # rewriting is an optimisation: never fatal
    extras = []
    for q in json.loads(reply.text)["queries"]:
        q = q.strip()
        if q and q.lower() != question.lower() and q not in extras:
            extras.append(q)
    return [question, *extras[:max_extra]]
