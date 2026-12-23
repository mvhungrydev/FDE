"""A token-bucket rate limiter for asyncio code."""

import asyncio
import time
from collections.abc import Awaitable, Callable

# Floating-point arithmetic is inexact: 0.1 * 10 can come out as 0.9999999999999999.
# Without a little tolerance, acquire() could sleep for 1e-17s forever.
EPSILON = 1e-9


class TokenBucket:
    """Allow `rate` operations per second on average, with bursts up to `capacity`.

    The bucket holds up to `capacity` tokens and refills at `rate` tokens per
    second. Each operation takes one token (or more); when the bucket is empty,
    acquire() waits exactly as long as it takes for enough tokens to drip back in.
    """

    def __init__(
        self,
        rate: float,
        capacity: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if rate <= 0 or capacity <= 0:
            raise ValueError("rate and capacity must be positive")
        self._rate = rate
        self._capacity = capacity
        self._clock = clock
        self._sleep = sleep
        self._tokens = capacity
        self._updated = clock()
        self._lock = asyncio.Lock()

    @property
    def available(self) -> float:
        """Tokens available right now (after refilling)."""
        self._refill()
        return self._tokens

    async def acquire(self, tokens: float = 1.0) -> None:
        """Wait until `tokens` are available, then take them."""
        # TODO (Stage 2):
        #   - more tokens than the capacity can never succeed: raise ValueError
        #   - hold self._lock while waiting, so callers are served one at a time
        #   - loop: refill; if there are enough tokens (allowing EPSILON for
        #     float rounding), take them and return; otherwise sleep for
        #     exactly as long as the missing tokens take to drip in
        raise NotImplementedError

    def _refill(self) -> None:
        # TODO (Stage 2): add (time since last refill) x rate tokens, never above
        # capacity, and remember when this refill happened.
        raise NotImplementedError
