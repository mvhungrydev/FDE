"""Where a claim goes. Every route ends with a person; fast track is one click."""

from __future__ import annotations

from claimdesk.checks import Finding

FAST_TRACK_LIMIT = 1000.0
ROUTES = ("fast_track", "handler", "decline_review", "siu")


def route(findings: list[Finding], amount: float) -> str:
    # TODO 4: decline_review beats siu beats handler beats fast_track
    raise NotImplementedError("TODO 4")
