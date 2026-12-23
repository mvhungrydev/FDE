"""Run many async jobs with a fixed number of workers, collecting every outcome."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Outcome[T]:
    """What happened to one job: a value, or the exception it raised."""

    key: str
    value: T | None = None
    error: Exception | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


async def run_all[T](
    jobs: Mapping[str, Callable[[], Awaitable[T]]], *, concurrency: int
) -> dict[str, Outcome[T]]:
    """Run every job, at most `concurrency` at a time.

    A failing job never stops the others: its exception is captured in its
    Outcome. Results come back keyed and in the same order as `jobs`.
    """
    if concurrency < 1:
        raise ValueError("concurrency must be at least 1")
    queue: asyncio.Queue[str] = asyncio.Queue()
    for key in jobs:
        queue.put_nowait(key)
    results: dict[str, Outcome[T]] = {}

    async def worker() -> None:
        while True:
            try:
                key = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            try:
                results[key] = Outcome(key, value=await jobs[key]())
            except Exception as exc:  # noqa: BLE001  (we report every failure, not crash)
                results[key] = Outcome(key, error=exc)

    async with asyncio.TaskGroup() as group:
        for _ in range(min(concurrency, len(jobs))):
            group.create_task(worker())
    return {key: results[key] for key in jobs}
