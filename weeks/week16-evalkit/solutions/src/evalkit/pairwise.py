"""Pairwise judging: "which answer is better?" with the order swapped.

Judges, like people, favour whichever answer they read first (position bias) and longer
answers (verbosity bias). Ask twice, A-then-B and B-then-A. Count a win only when both
orders agree; otherwise it's a tie, and the rate of disagreement tells you how much
position bias you're fighting.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

import anthropic
from llmdesk.client import FAST_MODEL, complete
from llmdesk.costs import Ledger

from evalkit.data import Row

SCHEMA = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "better": {"type": "string", "enum": ["first", "second", "tie"]},
    },
    "required": ["reasoning", "better"],
    "additionalProperties": False,
}

PROMPT = """Which answer to the customer's question is better? Judge correctness against the
reference first, then completeness. Length is not a virtue. Answer "tie" if neither is better.

<question>{question}</question>
<reference_answer>{reference}</reference_answer>
<first_answer>{first}</first_answer>
<second_answer>{second}</second_answer>"""

Ask = Callable[[str, str, str, str], str]  # (question, reference, first, second) -> verdict


def llm_ask(client: anthropic.Anthropic, ledger: Ledger, model: str = FAST_MODEL) -> Ask:
    def ask(question: str, reference: str, first: str, second: str) -> str:
        reply = complete(
            client,
            ledger,
            purpose="pairwise",
            model=model,
            max_tokens=400,
            thinking={"type": "disabled"},
            output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[
                {
                    "role": "user",
                    "content": PROMPT.format(
                        question=question, reference=reference, first=first, second=second
                    ),
                }
            ],
        )
        return json.loads(reply.text)["better"]

    return ask


@dataclass
class PairwiseReport:
    wins: Counter = field(default_factory=Counter)  # "A", "B", "tie", "inconsistent"
    details: list[str] = field(default_factory=list)

    @property
    def position_bias(self) -> float:
        total = sum(self.wins.values())
        return self.wins["inconsistent"] / total if total else 0.0


def decide(forward: str, backward: str) -> str:
    """forward: verdict with A first; backward: verdict with B first -> A, B, tie or
    inconsistent."""
    as_a_first = {"first": "A", "second": "B", "tie": "tie"}[forward]
    as_b_first = {"first": "B", "second": "A", "tie": "tie"}[backward]
    return as_a_first if as_a_first == as_b_first else "inconsistent"


def compare(pairs: list[tuple[Row, Row]], ask: Ask) -> PairwiseReport:
    report = PairwiseReport()
    for a, b in pairs:
        forward = ask(a.question, a.reference, a.answer, b.answer)
        backward = ask(a.question, a.reference, b.answer, a.answer)
        outcome = decide(forward, backward)
        report.wins[outcome] += 1
        report.details.append(
            f"{a.id}: {outcome} (A-first said {forward}, B-first said {backward})"
        )
    return report
