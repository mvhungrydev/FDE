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
    problems = []
    covered: set[str] = set()
    for c in raw.get("controls", []):
        name = c.get("id", "?")
        if not str(c.get("owner", "")).strip():
            problems.append(f"{name}: no owner")
        status = c.get("status")
        if status == "open":
            problems.append(f"{name}: still open")
        elif status == "accepted_risk":
            if not c.get("accepted_by"):
                problems.append(f"{name}: accepted risk with no accepted_by")
            until = c.get("until")
            if not until or date.fromisoformat(str(until)) <= today:
                problems.append(f"{name}: accepted risk needs a future 'until' date")
        elif status != "done":
            problems.append(f"{name}: unknown status {status!r}")
        evidence = str(c.get("evidence", ""))
        if not evidence:
            problems.append(f"{name}: no evidence")
        elif not evidence.startswith("https://") and not (root / evidence).exists():
            problems.append(f"{name}: evidence {evidence} does not exist")
        covered |= set(c.get("owasp", []))
    for item in raw.get("not_applicable", []):
        if not str(item.get("reason", "")).strip():
            problems.append(f"{item.get('owasp')}: not applicable needs a reason")
        covered.add(item.get("owasp"))
    problems += [f"{cat}: not covered by any control" for cat in sorted(OWASP_2026 - covered)]
    return problems
