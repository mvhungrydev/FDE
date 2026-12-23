"""Tests for relay.ratelimit. Async tests run with asyncio.run: no plugin needed."""

import asyncio

import pytest

from relay.ratelimit import TokenBucket


class FakeTime:
    """A clock plus an async sleep that moves it, so waiting costs no real time."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def bucket(t: FakeTime, rate=2.0, capacity=4.0) -> TokenBucket:
    return TokenBucket(rate, capacity, clock=t.clock, sleep=t.sleep)


@pytest.mark.parametrize(("rate", "capacity"), [(0, 1), (1, 0), (-1, 5)])
def test_nonsense_settings_are_rejected(rate, capacity):
    with pytest.raises(ValueError):
        TokenBucket(rate, capacity)


def test_starts_full_and_allows_a_burst():
    t = FakeTime()
    b = bucket(t)

    async def main():
        for _ in range(4):
            await b.acquire()

    asyncio.run(main())
    assert t.sleeps == []  # a burst of 4 fits in a full bucket of 4


def test_waits_exactly_long_enough_when_empty():
    t = FakeTime()
    b = bucket(t, rate=2, capacity=4)

    async def main():
        for _ in range(5):
            await b.acquire()

    asyncio.run(main())
    assert t.sleeps == [0.5]  # one token at 2 per second takes half a second


def test_refills_over_time_but_never_above_capacity():
    t = FakeTime()
    b = bucket(t, rate=2, capacity=4)

    async def main():
        for _ in range(4):
            await b.acquire()

    asyncio.run(main())
    assert b.available == 0
    t.now += 1
    assert b.available == 2
    t.now += 100
    assert b.available == 4


def test_long_run_rate_is_respected():
    t = FakeTime()
    b = bucket(t, rate=10, capacity=1)

    async def main():
        for _ in range(101):
            await b.acquire()

    asyncio.run(main())
    assert t.now == pytest.approx(10.0)  # first token is free; 100 more at 10/s


def test_concurrent_callers_share_the_rate():
    t = FakeTime()
    b = bucket(t, rate=5, capacity=1)

    async def main():
        await asyncio.gather(*(b.acquire() for _ in range(11)))

    asyncio.run(main())
    assert t.now == pytest.approx(2.0)


def test_taking_more_than_capacity_is_an_error():
    b = bucket(FakeTime(), capacity=4)
    with pytest.raises(ValueError):
        asyncio.run(b.acquire(5))


def test_multi_token_acquire():
    t = FakeTime()
    b = bucket(t, rate=1, capacity=3)

    async def main():
        await b.acquire(3)
        await b.acquire(2)

    asyncio.run(main())
    assert t.now == pytest.approx(2.0)
