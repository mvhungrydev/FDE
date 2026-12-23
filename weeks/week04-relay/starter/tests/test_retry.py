"""Tests for relay.retry."""

import random
from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from relay.retry import RetryPolicy, retry_after_seconds

# --- Stage 2: RetryPolicy -------------------------------------------------------


def test_defaults():
    policy = RetryPolicy()
    assert policy.max_attempts == 5
    assert 429 in policy.retry_statuses and 503 in policy.retry_statuses
    assert 404 not in policy.retry_statuses


@pytest.mark.parametrize("kwargs", [{"max_attempts": 0}, {"base_delay": -1}, {"max_delay": -1}])
def test_nonsense_settings_are_rejected(kwargs):
    with pytest.raises(ValueError):
        RetryPolicy(**kwargs)


def test_delay_ceiling_doubles_each_attempt():
    policy = RetryPolicy(base_delay=1, max_delay=100)
    always_max = random.Random()
    always_max.uniform = lambda low, high: high  # type: ignore[method-assign]
    assert [policy.delay(n, always_max) for n in (1, 2, 3, 4)] == [1, 2, 4, 8]


def test_delay_never_exceeds_max_delay():
    policy = RetryPolicy(base_delay=1, max_delay=5)
    always_max = random.Random()
    always_max.uniform = lambda low, high: high  # type: ignore[method-assign]
    assert policy.delay(10, always_max) == 5


@given(attempt=st.integers(min_value=1, max_value=30), seed=st.integers())
def test_delay_is_always_within_bounds(attempt, seed):
    policy = RetryPolicy(base_delay=0.5, max_delay=30)
    delay = policy.delay(attempt, random.Random(seed))
    assert 0 <= delay <= min(30, 0.5 * 2 ** (attempt - 1))


def test_same_seed_same_delays():
    policy = RetryPolicy()
    first = [policy.delay(n, random.Random(7)) for n in range(1, 5)]
    second = [policy.delay(n, random.Random(7)) for n in range(1, 5)]
    assert first == second


# --- Stage 2: retry_after_seconds ---------------------------------------------------

NOW = datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, None),
        ("120", 120.0),
        (" 3 ", 3.0),
        ("Thu, 15 Jan 2026 12:00:30 GMT", 30.0),
        ("Thu, 15 Jan 2026 11:59:00 GMT", 0.0),  # in the past: don't wait
        ("soon", None),
        ("-5", None),
        ("", None),
    ],
)
def test_retry_after(header, expected):
    assert retry_after_seconds(header, now=NOW) == expected
