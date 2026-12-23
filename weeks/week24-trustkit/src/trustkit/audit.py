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
        # TODO 5: walk lines; check JSON, seq, prev == previous mac, and the mac itself
        raise NotImplementedError("TODO 5")
