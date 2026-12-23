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
    # TODO 3: sort by start; refuse overlaps (naming both spans); keep the text
    raise NotImplementedError("TODO 3")
