"""A regression gate for CI: fail the build when quality drops.

baseline.json holds the metrics of the version you trust, and a tolerance for each
(small evals are noisy: on 32 questions, one answer is 3 points). A change ships only
if every metric is at least baseline minus tolerance. Raising the baseline is a
deliberate, reviewed edit, never automatic.
"""

from __future__ import annotations

import json  # noqa: F401 - used in TODO 6
from pathlib import Path


def check_gate(current: dict[str, float], baseline_path: str | Path) -> list[str]:
    """Return one line per failed metric (empty list: the gate passes)."""
    # TODO 6: every baseline metric must be present and >= value - tolerance
    raise NotImplementedError("TODO 6")
