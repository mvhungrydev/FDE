"""Tests for gateway.breaker."""

import pytest

from gateway.breaker import CircuitBreaker, CircuitOpenError, State


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def boom():
    raise RuntimeError("upstream down")


def make(clock, threshold=3, reset=30.0):
    return CircuitBreaker("crm", failure_threshold=threshold, reset_after=reset, clock=clock)


def fail(breaker, times):
    for _ in range(times):
        with pytest.raises(RuntimeError):
            breaker.call(boom)


def test_passes_results_through():
    assert make(Clock()).call(lambda: 42) == 42


def test_opens_after_threshold_failures_in_a_row():
    breaker = make(Clock())
    fail(breaker, 2)
    assert breaker.state is State.CLOSED
    fail(breaker, 1)
    assert breaker.state is State.OPEN


def test_open_breaker_fails_fast_without_calling():
    breaker = make(Clock(), threshold=1)
    fail(breaker, 1)
    calls = []
    with pytest.raises(CircuitOpenError) as caught:
        breaker.call(lambda: calls.append(1))
    assert calls == []
    assert caught.value.retry_in == pytest.approx(30)


def test_success_resets_the_failure_count():
    breaker = make(Clock())
    fail(breaker, 2)
    breaker.call(lambda: "ok")
    fail(breaker, 2)
    assert breaker.state is State.CLOSED


def test_half_open_after_cooling_off_and_closes_on_success():
    clock = Clock()
    breaker = make(clock, threshold=1, reset=10)
    fail(breaker, 1)
    clock.now = 10
    assert breaker.state is State.HALF_OPEN
    assert breaker.call(lambda: "back") == "back"
    assert breaker.state is State.CLOSED


def test_failed_trial_reopens_immediately():
    clock = Clock()
    breaker = make(clock, threshold=3, reset=10)
    fail(breaker, 3)
    clock.now = 10
    fail(breaker, 1)  # one failed trial is enough
    assert breaker.state is State.OPEN
    clock.now = 15
    with pytest.raises(CircuitOpenError):
        breaker.call(lambda: None)


@pytest.mark.parametrize(("threshold", "reset"), [(0, 10), (3, 0)])
def test_nonsense_settings(threshold, reset):
    with pytest.raises(ValueError):
        CircuitBreaker("x", failure_threshold=threshold, reset_after=reset)
