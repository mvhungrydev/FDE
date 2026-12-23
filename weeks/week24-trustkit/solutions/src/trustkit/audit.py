"""A tamper-evident audit log: each entry carries an HMAC over itself and the previous
entry's MAC. Change, delete, insert or reorder any line and verification fails at that
line. (It shows tampering; it does not prevent it. Ship the log somewhere the app cannot
rewrite, such as CloudWatch Logs or an S3 bucket with Object Lock, as well.)
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

GENESIS = "0" * 64


def _mac(key: bytes, prev: str, body: dict[str, Any]) -> str:
    payload = prev + json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()


@dataclass
class AuditChain:
    path: Path
    key: bytes

    def last_mac(self) -> str:
        if not self.path.exists():
            return GENESIS
        lines = self.path.read_text().splitlines()
        return json.loads(lines[-1])["mac"] if lines else GENESIS

    def append(self, actor: str, action: str, **details: Any) -> dict[str, Any]:
        body = {
            "seq": self._next_seq(),
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "actor": actor,
            "action": action,
            "details": details,
        }
        prev = self.last_mac()
        entry = body | {"prev": prev, "mac": _mac(self.key, prev, body)}
        with self.path.open("a") as out:
            out.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def _next_seq(self) -> int:
        if not self.path.exists():
            return 1
        return sum(1 for line in self.path.read_text().splitlines() if line) + 1

    def verify(self, expected_head: str | None = None) -> list[str]:
        """Every broken link, as 'line N: why'. Empty = the chain is intact.

        A chain cannot show that its newest lines were cut off. Pass expected_head (the
        last MAC you published elsewhere, e.g. every hour to CloudWatch) to catch that."""
        problems: list[str] = []
        prev = GENESIS
        lines = self.path.read_text().splitlines() if self.path.exists() else []
        for number, line in enumerate(lines, 1):
            try:
                entry = json.loads(line)
            except ValueError:
                problems.append(f"line {number}: not JSON")
                break
            body = {k: v for k, v in entry.items() if k not in ("prev", "mac")}
            if entry.get("seq") != number:
                problems.append(f"line {number}: seq {entry.get('seq')}, expected {number}")
            if entry.get("prev") != prev:
                problems.append(f"line {number}: does not follow the previous entry")
            if entry.get("mac") != _mac(self.key, entry.get("prev", ""), body):
                problems.append(f"line {number}: contents changed (MAC mismatch)")
            prev = entry.get("mac", "")
        if expected_head is not None and prev != expected_head:
            problems.append("the log ends before the last published head (truncated?)")
        return problems
