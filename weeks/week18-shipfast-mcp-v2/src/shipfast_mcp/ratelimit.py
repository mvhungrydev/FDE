"""Per-caller rate limits: a token bucket for each subject.

An agent in a loop can call a tool hundreds of times a minute. A limit per person keeps
one runaway client from slowing everyone down, and tells the model when to try again.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from mcp.server.mcpserver.exceptions import ToolError  # noqa: F401 - used in TODO 5


@dataclass
class RateLimiter:
    rate: float = 2.0  # tokens added per second
    burst: int = 20  # bucket size: how many calls in a quick burst
    clock: Callable[[], float] = time.monotonic
    _buckets: dict[str, tuple[float, float]] = field(default_factory=dict)  # subject->(tokens, t)

    def take(self, subject: str) -> None:
        """Spend one token for this subject, or raise a ToolError saying when to retry."""
        # TODO 5: refill by elapsed time (capped at burst), spend one or refuse with a wait
        return  # no limit yet
