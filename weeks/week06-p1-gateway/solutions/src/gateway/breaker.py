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
        if self._opened_at is None:
            return State.CLOSED
        if self._clock() - self._opened_at >= self._reset_after:
            return State.HALF_OPEN
        return State.OPEN

    def call[T](self, fn: Callable[[], T]) -> T:
        """Run fn through the breaker."""
        state = self.state
        if state is State.OPEN:
            assert self._opened_at is not None
            raise CircuitOpenError(self.name, self._reset_after - (self._clock() - self._opened_at))
        try:
            result = fn()
        except Exception:
            self._record_failure(trial=state is State.HALF_OPEN)
            raise
        self._failures = 0
        self._opened_at = None
        return result

    def _record_failure(self, *, trial: bool) -> None:
        self._failures += 1
        if trial or self._failures >= self._threshold:
            self._opened_at = self._clock()
