"""JSON logs that carry the trace id, so a log line leads straight to its trace.

{"ts": "...", "level": "WARNING", "logger": "p3", "message": "...",
 "trace_id": "4bf92f35...", "span_id": "00f067aa...", "ticket_id": "P3-0007"}
"""

from __future__ import annotations

import json  # noqa: F401 - used in TODO 3
import logging
from datetime import UTC, datetime  # noqa: F401 - used in TODO 3

from opentelemetry import trace  # noqa: F401 - used in TODO 3

EXTRA_FIELDS = ("ticket_id", "shipment_id", "step", "outcome")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # selected extra fields; the exception text if any
        entry = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        context = trace.get_current_span().get_span_context()
        if context.is_valid:
            entry["trace_id"] = format(context.trace_id, "032x")
            entry["span_id"] = format(context.span_id, "016x")
        for name in EXTRA_FIELDS:
            if hasattr(record, name):
                entry[name] = getattr(record, name)
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)
