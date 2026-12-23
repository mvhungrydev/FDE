"""Where a claim goes. Every route ends with a person; fast track is one click."""

from __future__ import annotations

from claimdesk.checks import Finding

FAST_TRACK_LIMIT = 1000.0
ROUTES = ("fast_track", "handler", "decline_review", "siu")


def route(findings: list[Finding], amount: float) -> str:
    severities = {f.severity for f in findings}
    if "block" in severities:
        return "decline_review"
    if "fraud" in severities:
        return "siu"
    if "review" in severities or amount > FAST_TRACK_LIMIT:
        return "handler"
    return "fast_track"
