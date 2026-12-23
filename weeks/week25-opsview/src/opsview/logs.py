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
        # TODO 3: base fields; trace and span ids from the current span when there is one;
        raise NotImplementedError("TODO 3")
