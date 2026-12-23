"""Tests for relay.jobs."""

import asyncio

import pytest

from relay.jobs import Outcome, run_all


class Tracker:
    """Counts how many jobs are running at once."""

    def __init__(self) -> None:
        self.active = 0
        self.peak = 0

    def job(self, value, fail=False):
        async def run():
            self.active += 1
            self.peak = max(self.peak, self.active)
            await asyncio.sleep(0)  # give other jobs a chance to start
            await asyncio.sleep(0)
            self.active -= 1
            if fail:
                raise RuntimeError(f"job {value} failed")
            return value

        return run


def test_runs_every_job_and_keeps_order():
    t = Tracker()
    jobs = {f"k{n}": t.job(n) for n in range(10)}
    results = asyncio.run(run_all(jobs, concurrency=3))
    assert list(results) == [f"k{n}" for n in range(10)]
    assert [r.value for r in results.values()] == list(range(10))


@pytest.mark.parametrize("limit", [1, 3, 7])
def test_never_more_than_concurrency_at_once(limit):
    t = Tracker()
    asyncio.run(run_all({f"k{n}": t.job(n) for n in range(20)}, concurrency=limit))
    assert t.peak == limit


def test_failures_are_captured_not_raised():
    t = Tracker()
    jobs = {"a": t.job(1), "b": t.job(2, fail=True), "c": t.job(3)}
    results = asyncio.run(run_all(jobs, concurrency=2))
    assert results["a"] == Outcome("a", value=1)
    assert results["c"].ok and results["c"].value == 3
    assert not results["b"].ok
    assert isinstance(results["b"].error, RuntimeError)


def test_no_jobs():
    assert asyncio.run(run_all({}, concurrency=5)) == {}


def test_concurrency_must_be_positive():
    with pytest.raises(ValueError):
        asyncio.run(run_all({}, concurrency=0))


def test_it_is_actually_concurrent():
    async def slow():
        await asyncio.sleep(0.05)
        return 1

    async def main():
        loop = asyncio.get_running_loop()
        start = loop.time()
        await run_all({str(n): slow for n in range(10)}, concurrency=10)
        return loop.time() - start

    assert asyncio.run(main()) < 0.3  # 10 x 0.05s in sequence would be 0.5s
