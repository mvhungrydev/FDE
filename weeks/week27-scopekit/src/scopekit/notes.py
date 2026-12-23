"""Discovery-call notes.

Notes are markdown. Lines that start with a tag are what scopekit reads:

    FACT: 40% of claims arrive by email with photos attached        (who: Priya, ops lead)
    ASSUME: adjusters will accept a suggested reserve if it shows its reasons
    RISK: the policy system has no API; exports are nightly CSV
    ASK: how many claims a year are total losses?
    QUOTE: "Every claim gets typed in twice."                       (who: Priya)
    DECIDE: first version covers auto glass claims only

A note in brackets at the end, `(who: name)`, records the source. Facts and quotes
without a source are weaker evidence, so `check` reports them.
"""

from __future__ import annotations

import re
from collections import Counter  # noqa: F401 - used in TODO 2
from dataclasses import dataclass
from pathlib import Path

TAGS = ("FACT", "ASSUME", "RISK", "ASK", "QUOTE", "DECIDE")
LINE = re.compile(
    r"^\s*[-*]?\s*(?P<tag>[A-Z]+):\s*(?P<text>.+?)\s*(?:\(who:\s*(?P<who>[^)]+)\))?\s*$"
)
NEEDS_SOURCE = ("FACT", "QUOTE")


@dataclass(frozen=True)
class Item:
    tag: str
    text: str
    who: str | None
    call: str
    line: int


def parse(text: str, call: str) -> list[Item]:
    """Every tagged line in one call's notes, in order. Unknown tags are ignored."""
    items: list[Item] = []
    # TODO 1: for each numbered line, match LINE; keep tags in TAGS; strip who
    raise NotImplementedError("TODO 1")
    return items


def load(folder: Path) -> list[Item]:
    items: list[Item] = []
    for path in sorted(folder.glob("call-*.md")):
        items += parse(path.read_text(), path.stem)
    return items


def check(items: list[Item]) -> list[str]:
    """What a reviewer would push back on before you write a proposal."""
    # TODO 2: the four checks described in the Week 27 tab
    raise NotImplementedError("TODO 2")


def summary(items: list[Item]) -> str:
    """Markdown grouped by tag, for the top of the proposal's appendix."""
    titles = {
        "FACT": "What we know",
        "QUOTE": "In their words",
        "ASSUME": "What we assume",
        "RISK": "Risks",
        "ASK": "Open questions",
        "DECIDE": "Agreed",
    }
    out = []
    for tag in ("DECIDE", "FACT", "QUOTE", "ASSUME", "RISK", "ASK"):
        chosen = [i for i in items if i.tag == tag]
        if chosen:
            out.append(f"## {titles[tag]}\n")
            out += [
                f"- {i.text}" + (f" ({i.who}, {i.call})" if i.who else f" ({i.call})")
                for i in chosen
            ]
            out.append("")
    return "\n".join(out)
