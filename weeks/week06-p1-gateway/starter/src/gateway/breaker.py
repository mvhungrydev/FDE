"""A circuit breaker: stop calling an upstream that keeps failing, and fail fast instead."""

import time
from collections.abc import Callable
from enum import StrEnum


class State(StrEnum):
    CLOSED = "closed"  # normal: calls go through
    OPEN = "open"  # failing: calls are refused straight away
    HALF_OPEN = "half_open"  # cooling-off over: let one trial call through


class CircuitOpenError(Exception):
    """Raised instead of calling an upstream that is known to be failing."""

    def __init__(self, name: str, retry_in: float) -> None:
        super().__init__(f"{name} is unavailable; not retrying for another {retry_in:.0f}s")
        self.name = name
        self.retry_in = retry_in


class CircuitBreaker:
    """Opens after `failure_threshold` failures in a row; tries again after `reset_after`."""

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int = 3,
        reset_after: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1 or reset_after <= 0:
            raise ValueError("failure_threshold must be >= 1 and reset_after > 0")
        self.name = name
        self._threshold = failure_threshold
        self._reset_after = reset_after
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> State:
        # TODO (Stage 2): CLOSED if it has never opened; HALF_OPEN once reset_after
        # seconds have passed since it opened; otherwise OPEN.
        raise NotImplementedError

    def call[T](self, fn: Callable[[], T]) -> T:
        """Run fn through the breaker."""
        # TODO (Stage 2):
        #   - OPEN: raise CircuitOpenError(name, seconds until it may half-open)
        #           WITHOUT calling fn
        #   - otherwise call fn. If it raises: record the failure, then re-raise.
        #     A failure while HALF_OPEN (the trial call) reopens straight away.
        #   - on success: reset the failure count and close the breaker
        raise NotImplementedError

    def _record_failure(self, *, trial: bool) -> None:
        raise NotImplementedError  # TODO (Stage 2)
