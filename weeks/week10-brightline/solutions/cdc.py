"""Keep a replica of the work-order database up to date from its change stream.

Events look like Debezium's (the most common open-source CDC tool):

    {"op": "u", "lsn": 1042, "before": {...}, "after": {"id": "WO-00017", ...}}

op is c (create), u (update), d (delete) or r (read: a row from the initial snapshot).
lsn is the position in the database's write-ahead log: a later change has a larger lsn.

The stream is at-least-once and only ordered per partition, so the replica must cope
with duplicates and with an old event arriving after a newer one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

OPS = {"c", "u", "d", "r"}


@dataclass(frozen=True)
class Change:
    op: str
    lsn: int
    key: str
    row: dict[str, Any] | None  # None for a delete

    @classmethod
    def from_event(cls, event: dict[str, Any], key_field: str = "id") -> Change:
        op = event.get("op")
        if op not in OPS:
            raise ValueError(f"unknown op {op!r}")
        image = event.get("before") if op == "d" else event.get("after")
        if not image or key_field not in image:
            raise ValueError(f"{op} event without a {key_field!r} in its row image")
        return cls(
            op=op,
            lsn=int(event["lsn"]),
            key=str(image[key_field]),
            row=None if op == "d" else dict(image),
        )


@dataclass
class Replica:
    """key -> (lsn of the change we hold, row or None for a tombstone)."""

    rows: dict[str, tuple[int, dict[str, Any] | None]] = field(default_factory=dict)
    checkpoint: int = 0  # the highest lsn applied: where to resume after a restart

    def apply(self, change: Change) -> bool:
        """Apply one change. Return False if it was stale or a duplicate and changed nothing."""
        current = self.rows.get(change.key)
        if current is not None and current[0] >= change.lsn:
            return False
        self.rows[change.key] = (change.lsn, change.row)
        self.checkpoint = max(self.checkpoint, change.lsn)
        return True

    def apply_all(self, events: list[dict[str, Any]]) -> dict[str, int]:
        stats = {"applied": 0, "skipped": 0}
        for event in events:
            if self.apply(Change.from_event(event)):
                stats["applied"] += 1
            else:
                stats["skipped"] += 1
        return stats

    def get(self, key: str) -> dict[str, Any] | None:
        entry = self.rows.get(key)
        return None if entry is None else entry[1]

    def live(self) -> dict[str, dict[str, Any]]:
        """Every row that currently exists (tombstones left out)."""
        return {key: row for key, (_, row) in self.rows.items() if row is not None}
