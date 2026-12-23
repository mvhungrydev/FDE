"""The reviewer stays in charge: every finding is accepted, rejected or edited by a named
person, and every decision is kept, including the ones later revised."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from redline.cite import Span
from redline.playbook import Assessment
from redline.redline import Edit


class ReviewError(ValueError):
    pass


@dataclass(frozen=True)
class Decision:
    finding: int  # index into the assessments
    reviewer: str
    action: str  # accept | reject | edit
    at: datetime
    reason: str = ""
    new_text: str = ""


class ReviewLog:
    def __init__(self, assessments: list[Assessment]):
        self.assessments = assessments
        self.history: list[Decision] = []

    def decide(self, d: Decision, revise: bool = False) -> None:
        # reason; edit needs new text; a second decision on a finding needs revise=True
        if not 0 <= d.finding < len(self.assessments):
            raise ReviewError(f"no finding #{d.finding}")
        if not d.reviewer.strip():
            raise ReviewError("a named reviewer must decide")
        if d.action not in ("accept", "reject", "edit"):
            raise ReviewError(f"unknown action {d.action!r}")
        if d.action == "reject" and not d.reason.strip():
            raise ReviewError("say why you rejected it")
        if d.action == "edit" and not d.new_text.strip():
            raise ReviewError("an edit needs the new text")
        if not revise and any(x.finding == d.finding for x in self.history):
            raise ReviewError(f"finding #{d.finding} is already decided; revise it instead")
        self.history.append(d)

    def final(self) -> dict[int, Decision]:
        latest: dict[int, Decision] = {}
        for d in self.history:
            latest[d.finding] = d
        return latest

    def open(self) -> list[int]:
        decided = self.final()
        return [i for i in range(len(self.assessments)) if i not in decided]

    def edits(self) -> list[Edit]:
        """The redline: accepted playbook fallbacks and reviewers' own wording."""
        out = []
        for i, d in sorted(self.final().items()):
            a = self.assessments[i]
            span = Span(a.finding.start, a.finding.end)
            if d.action == "edit":
                out.append(Edit(span, d.new_text))
            elif d.action == "accept" and a.position != "preferred" and a.fallback is not None:
                out.append(Edit(span, "" if a.fallback.startswith("Delete") else a.fallback))
        return out
