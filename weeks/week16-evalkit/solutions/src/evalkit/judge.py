"""An LLM judge: grade an answer against a reference and the retrieved contexts.

Two separate questions, because they fail separately:
- correct:  does it answer the question as the reference does?
- faithful: is every claim supported by the contexts the system was given?
A stale policy quoted accurately is faithful but incorrect; a true fact the system
"just knew" is correct but unfaithful. Production needs both.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import anthropic
from llmdesk.client import FAST_MODEL, complete
from llmdesk.costs import Ledger

from evalkit.data import Row

# Reasoning comes first: the model writes its justification before its verdict.
# (Structured outputs keep property order: required fields first, in schema order.)
SCHEMA = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "correct": {"type": "string", "enum": ["correct", "partial", "incorrect"]},
        "faithful": {"type": "boolean"},
    },
    "required": ["reasoning", "correct", "faithful"],
    "additionalProperties": False,
}

RUBRIC = """You grade answers from ShipFast's support assistant. Be strict and consistent.

correct:
- "correct": gives the reference's key facts (numbers, conditions, yes/no). Extra true
  detail is fine. Wording may differ.
- "partial": the core is right but a required condition or key fact is missing.
- "incorrect": wrong facts, answers a different question, refuses when the reference has
  an answer, or answers when the reference says the knowledge base doesn't cover it.
  ("I can't find that in ShipFast's documents." is correct only when the reference says
  the question isn't covered.)

faithful: true only if EVERY claim in the answer is stated in the contexts below, even
if the claim is true in the real world. An abstention is faithful.

Write one or two sentences of reasoning first, then the verdicts."""


@dataclass(frozen=True)
class Verdict:
    correct: str
    faithful: bool
    reasoning: str
    cost: float = 0.0


def judge_prompt(row: Row) -> str:
    """Everything the judge needs, clearly separated; the answer comes last."""
    contexts = "\n\n".join(
        f"[{i}] ({c['id']})\n{c['text']}" for i, c in enumerate(row.contexts, start=1)
    )
    return (
        f"<question>{row.question}</question>\n\n"
        f"<reference_answer>{row.reference}</reference_answer>\n\n"
        f"<contexts>\n{contexts}\n</contexts>\n\n"
        f"<answer_to_grade>{row.answer}</answer_to_grade>"
    )


def judge(
    client: anthropic.Anthropic, ledger: Ledger, row: Row, *, model: str = FAST_MODEL
) -> Verdict:
    request = {
        "model": model,
        "max_tokens": 600,
        "system": RUBRIC,
        "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
        "messages": [{"role": "user", "content": judge_prompt(row)}],
    }
    if "haiku" in model:
        request["thinking"] = {"type": "disabled"}
    reply = complete(client, ledger, purpose="judge", **request)
    if reply.message.stop_reason != "end_turn":
        raise RuntimeError(f"judge stopped with {reply.message.stop_reason} on {row.id}")
    data = json.loads(reply.text)
    return Verdict(data["correct"], data["faithful"], data["reasoning"], reply.cost)
