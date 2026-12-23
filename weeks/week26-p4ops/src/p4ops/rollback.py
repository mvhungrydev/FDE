"""Roll P3 back on ECS to the last known-good task definition, and prove it worked.

A rollback you have never run is a hope, not a plan. This one is small enough to read in a
minute at 3 a.m.: find the target revision, point the service at it, wait until the
deployment is steady, check health, and record who did it and why.

The target is the last revision marked known-good (an SSM parameter your release process
writes after a canary is promoted), or else the newest revision older than the current
one. "The previous revision" is not always good: it may be the canary you just rolled
back from.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


class RollbackError(Exception):
    pass


def revision_of(arn: str) -> tuple[str, int]:
    """arn:aws:ecs:...:task-definition/p3-triage:42 -> ("p3-triage", 42)"""
    family, _, number = arn.rsplit("/", 1)[1].partition(":")
    return family, int(number)


@dataclass
class Rollback:
    ecs: Any
    ssm: Any
    cluster: str
    service: str
    known_good_parameter: str | None = None  # e.g. /p3/known-good-task-definition
    sleep: Callable[[float], None] = time.sleep
    log: list[str] = field(default_factory=list)

    def current(self) -> str:
        (svc,) = self.ecs.describe_services(cluster=self.cluster, services=[self.service])[
            "services"
        ]
        return svc["taskDefinition"]

    def target(self) -> str:
        """The revision to roll back to."""
        # TODO 1: known-good parameter if set (and not the current one); else the newest
        raise NotImplementedError("TODO 1")

    def run(self, reason: str, operator: str, timeout_s: float = 600, poll_s: float = 15) -> str:
        """Roll back and wait until the new deployment is the only one, fully running."""
        # TODO 2: update the service; poll until one deployment, PRIMARY, on the target,
        raise NotImplementedError("TODO 2")
