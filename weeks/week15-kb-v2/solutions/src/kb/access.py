"""Who may see which chunk, and which version is in force.

These are retrieval rules, applied BEFORE ranking. Filtering after retrieval
(fetch the top 5, then drop the internal ones) leaves you with 2 results instead of 5,
and any answer built on the unfiltered list has already seen what it shouldn't.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from kb.ingest import Chunk


@dataclass(frozen=True)
class Viewer:
    audiences: frozenset[str] = frozenset({"public"})
    as_of: date = field(default_factory=date.today)


PUBLIC = frozenset({"public"})
STAFF = frozenset({"public", "internal"})


class AccessPolicy:
    def __init__(self, chunks: list[Chunk]) -> None:
        self.effective = {c.doc_id: date.fromisoformat(c.meta["effective"]) for c in chunks}

    def allows(self, chunk: Chunk, viewer: Viewer) -> bool:
        """Audience must match; the document must be in force on viewer.as_of: already
        effective, and not replaced by a newer document that is itself in force."""
        if chunk.meta.get("audience") not in viewer.audiences:
            return False
        if date.fromisoformat(chunk.meta["effective"]) > viewer.as_of:
            return False
        newer = chunk.meta.get("superseded_by")
        return not (newer and newer in self.effective and self.effective[newer] <= viewer.as_of)

    def where(self, viewer: Viewer) -> Callable[[Chunk], bool]:
        return lambda chunk: self.allows(chunk, viewer)
