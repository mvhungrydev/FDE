"""Security sign-off, checked like code.

security/signoff.yaml lists controls: each has an owner, evidence (a file in the repo or
an https link), and a status. Accepted risks need who accepted them and until when. Every
OWASP LLM Top 10 (2026) category is covered by a control or marked not applicable with
a reason.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

OWASP_2026 = {f"LLM{n:02d}" for n in range(1, 11)}


def check(raw: dict[str, Any], root: Path, today: date) -> list[str]:
    # TODO 6: the rules in the module docstring, as listed in Lesson 4
    raise NotImplementedError("TODO 6")
