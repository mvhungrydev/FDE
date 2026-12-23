"""Run many async jobs with a fixed number of workers, collecting every outcome."""

import asyncio  # noqa: F401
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
        """TODO (Stage 3): True when there is no error."""
        raise NotImplementedError


async def run_all[T](
    jobs: Mapping[str, Callable[[], Awaitable[T]]], *, concurrency: int
) -> dict[str, Outcome[T]]:
    """Run every job, at most `concurrency` at a time.

    A failing job never stops the others: its exception is captured in its
    Outcome. Results come back keyed and in the same order as `jobs`.
    """
    # TODO (Stage 3): the worker-pool pattern from Lesson 3.
    #   - concurrency below 1 -> ValueError
    #   - put every key on an asyncio.Queue
    #   - start min(concurrency, len(jobs)) workers inside an asyncio.TaskGroup
    #   - each worker: take a key with get_nowait() until QueueEmpty, run its job,
    #     and store Outcome(key, value=...) or Outcome(key, error=exc)
    #   - return the outcomes in the same order as `jobs`
    raise NotImplementedError
