"""Deterministic checks: free, instant, and the first line of every eval.

They can't judge meaning, but they catch a lot: a wrong number, an answer where there
should be an abstention, a refusal where there should be an answer. Run them before
any LLM judge, and trust them more where they apply.
"""

from __future__ import annotations

import re

from evalkit.data import Row


def numbers(text: str) -> set[str]:
    """'$2.50 per pound, up to $25,000' -> {'2.50', '25000'}"""
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def check(row: Row) -> str:
    """'pass' or 'fail', with the rules:
    - unanswerable question: pass only if the system abstained
    - answerable question: fail if it abstained; fail if any number in the reference
      answer is missing from the system's answer; otherwise pass."""
    if not row.answerable:
        return "pass" if row.abstained else "fail"
    if row.abstained:
        return "fail"
    return "pass" if numbers(row.reference) <= numbers(row.answer) else "fail"
