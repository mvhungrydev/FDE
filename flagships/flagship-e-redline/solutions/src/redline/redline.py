"""Suggested changes, shown as a redline: ~~removed~~ **added**."""

from __future__ import annotations

from dataclasses import dataclass

from redline.cite import Span


@dataclass(frozen=True)
class Edit:
    span: Span
    new: str  # "" deletes the cited text


def render(text: str, edits: list[Edit]) -> str:
    """The whole contract with every edit marked. Overlapping edits are refused."""
    # between edits as it is; an edit is ~~old~~ then, unless deleting, a space and **new**
    ordered = sorted(edits, key=lambda e: e.span.start)
    for a, b in zip(ordered, ordered[1:], strict=False):
        if b.span.start < a.span.end:
            raise ValueError(
                f"edits overlap: {a.span.start}-{a.span.end} and {b.span.start}-{b.span.end}"
            )
    out, at = [], 0
    for e in ordered:
        out.append(text[at : e.span.start])
        old = text[e.span.start : e.span.end]
        out.append(f"~~{old}~~" + (f" **{e.new}**" if e.new else ""))
        at = e.span.end
    out.append(text[at:])
    return "".join(out)
