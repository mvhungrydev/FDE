"""When to retry, and how long to wait between attempts."""

import random  # noqa: F401
from dataclasses import dataclass
from datetime import UTC, datetime  # noqa: F401
from email.utils import parsedate_to_datetime  # noqa: F401

RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True)
class RetryPolicy:
    """How hard to try before giving up.

    max_attempts counts the first try: 5 means 1 try plus up to 4 retries.
    """

    max_attempts: int = 5
    base_delay: float = 0.5
    max_delay: float = 30.0
    retry_statuses: frozenset[int] = RETRYABLE_STATUSES

    def __post_init__(self) -> None:
        """TODO (Stage 2): raise ValueError if max_attempts < 1 or either delay is negative.

        __post_init__ runs straight after the dataclass's generated __init__.
        """

    def delay(self, attempt: int, rng: random.Random) -> float:
        """Seconds to wait after failed attempt number `attempt` (counting from 1).

        Exponential backoff with "full jitter": a random wait between 0 and
        base_delay * 2 ** (attempt - 1), never more than max_delay.
        """
        raise NotImplementedError  # TODO (Stage 2)


def retry_after_seconds(value: str | None, now: datetime | None = None) -> float | None:
    """Read a Retry-After header: either whole seconds ("120") or an HTTP date.

    Returns None when the header is missing or unreadable, and never a negative number.
    """
    # TODO (Stage 2):
    #   - None stays None
    #   - strip spaces; all digits -> float seconds
    #   - otherwise try email.utils.parsedate_to_datetime (raises TypeError or
    #     ValueError on junk -> return None); a date with no timezone is UTC
    #   - seconds from `now` (default: datetime.now(UTC)) until then, never negative
    raise NotImplementedError
