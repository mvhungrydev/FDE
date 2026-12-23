"""Exact citations: find the model's quote in the contract, or reject the finding.

Models copy text imperfectly: line breaks become spaces, straight quotes become curly.
Those are forgiven. Changed words are not: a quote that is not in the contract is not a
citation.
"""

from __future__ import annotations

from dataclasses import dataclass

FOLD = {"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'", "\u2013": "-", "\u2014": "-"}


@dataclass(frozen=True)
class Span:
    start: int
    end: int  # exclusive


def _normalise(text: str) -> tuple[str, list[int]]:
    """Fold quotes and dashes, collapse runs of whitespace to one space; also return, for
    each character of the result, its offset in the original text."""
    out: list[str] = []
    where: list[int] = []
    for i, ch in enumerate(text):
        ch = FOLD.get(ch, ch)
        if ch.isspace():
            if out and out[-1] == " ":
                continue
            ch = " "
        out.append(ch)
        where.append(i)
    return "".join(out), where


def locate(quote: str, text: str) -> Span | None:
    # match back to offsets in the original text; strip the quote's outer whitespace
    quote = quote.strip()
    if not quote:
        return None
    exact = text.find(quote)
    if exact >= 0:
        return Span(exact, exact + len(quote))
    norm_text, where = _normalise(text)
    norm_quote, _ = _normalise(quote)
    found = norm_text.find(norm_quote)
    if found < 0:
        return None
    return Span(where[found], where[found + len(norm_quote) - 1] + 1)
