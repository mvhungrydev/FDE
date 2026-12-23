"""An append-only audit log: who called what, with which arguments, and what happened.

One JSON object per line, so it can go to CloudWatch, Splunk or a file and be searched.
Write the record whatever happens: an audit log that skips failures hides exactly the
calls an investigation needs.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime  # noqa: F401 - used in TODO 4
from pathlib import Path
from typing import Any

from shipfast_mcp.access import Caller

MAX_TEXT = 200  # free text is truncated: logs are not a second copy of the data


@dataclass
class Record:
    outcome: str = "ok"  # ok | error | declined
    detail: str | None = None


@dataclass
class AuditLog:
    path: Path | None = None  # None = stderr (stdout belongs to the stdio protocol)
    records: list[dict[str, Any]] = field(default_factory=list)  # kept for tests

    def _write(self, entry: dict[str, Any]) -> None:
        self.records.append(entry)
        line = json.dumps(entry, sort_keys=True)
        if self.path is None:
            print(line, file=sys.stderr)
        else:
            with self.path.open("a") as out:
                out.write(line + "\n")

    @contextmanager
    def call(
        self, caller: Caller, tool: str, args: dict[str, Any], clock: Any = time.monotonic
    ) -> Iterator[Record]:
        """with audit.call(caller, "get_shipment", {...}) as rec: ...  (rec.outcome to change)"""
        record = Record()
        started = clock()
        try:
            yield record
        except Exception as exc:
            record.outcome, record.detail = "error", str(exc)[:MAX_TEXT]
            raise
        finally:
            self._write(
                {
                    "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
                    "subject": caller.subject,
                    "client_id": caller.client_id,
                    "tool": tool,
                    "args": {
                        k: (v[:MAX_TEXT] if isinstance(v, str) else v) for k, v in args.items()
                    },
                    "outcome": record.outcome,
                    "detail": record.detail,
                    "ms": round((clock() - started) * 1000, 1),
                }
            )
