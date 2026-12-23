"""A threat model kept as data, checked like code.

security/threats.yaml lists each threat to P3: the component, a STRIDE category, the
OWASP LLM Top 10 (2026) entry if it applies, likelihood and impact (1-5), and the
controls that address it. A control must point at evidence: a test that exists in this
repository ("tests/test_x.py::test_name") or a document. A threat model whose evidence
has quietly disappeared is worse than none, so the check fails when a test is renamed.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

import yaml

STRIDE = {
    "spoofing",
    "tampering",
    "repudiation",
    "information_disclosure",
    "denial_of_service",
    "elevation_of_privilege",
}
OWASP_LLM_2026 = {
    "LLM01": "Prompt Injection",
    "LLM02": "Sensitive Information Disclosure",
    "LLM03": "Excessive Agency",
    "LLM04": "Supply Chain",
    "LLM05": "Data and Model Poisoning",
    "LLM06": "Unbounded Consumption",
    "LLM07": "Misinformation",
    "LLM08": "Hidden Context Exposure",
    "LLM09": "Vector and Embedding Weaknesses",
    "LLM10": "Improper Output Handling",
}
STATUSES = {"mitigated", "partly_mitigated", "accepted", "open"}


@dataclass
class Threat:
    id: str
    title: str
    component: str
    stride: str
    likelihood: int
    impact: int
    status: str
    owasp: str | None = None
    controls: list[dict] = field(default_factory=list)
    accepted_by: str | None = None

    @property
    def risk(self) -> int:
        return self.likelihood * self.impact


def load(path: Path) -> list[Threat]:
    return [Threat(**raw) for raw in yaml.safe_load(path.read_text())["threats"]]


def test_names(root: Path) -> set[str]:
    """Every 'tests/file.py::test_function' that exists under root."""
    names = set()
    for path in sorted((root / "tests").rglob("test_*.py")):
        tree = ast.parse(path.read_text())
        rel = path.relative_to(root).as_posix()
        names |= {
            f"{rel}::{node.name}"
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            and node.name.startswith("test_")
        }
    return names


def check(threats: list[Threat], root: Path) -> list[str]:
    """Every problem in the threat model. Empty = it is complete and its evidence exists."""
    # mitigated threats need a test; accepted threats need someone who accepted them
    problems: list[str] = []
    tests = test_names(root)
    seen: set[str] = set()
    for t in threats:
        where = f"{t.id}"
        if t.id in seen:
            problems.append(f"{where}: duplicate id")
        seen.add(t.id)
        if t.stride not in STRIDE:
            problems.append(f"{where}: unknown STRIDE category {t.stride!r}")
        if t.owasp is not None and t.owasp not in OWASP_LLM_2026:
            problems.append(f"{where}: unknown OWASP LLM entry {t.owasp!r}")
        if t.status not in STATUSES:
            problems.append(f"{where}: unknown status {t.status!r}")
        for name, value in (("likelihood", t.likelihood), ("impact", t.impact)):
            if not (isinstance(value, int) and 1 <= value <= 5):
                problems.append(f"{where}: {name} must be 1-5")
        test_evidence = 0
        for control in t.controls:
            evidence = control.get("evidence", "")
            if "::" in evidence:
                if evidence not in tests:
                    problems.append(f"{where}: evidence {evidence} does not exist")
                else:
                    test_evidence += 1
            elif not evidence or not (root / evidence).exists():
                problems.append(f"{where}: evidence {evidence or '(none)'} not found")
        if t.status == "mitigated" and test_evidence == 0:
            problems.append(f"{where}: mitigated, but no control is backed by a test")
        if t.status == "accepted" and not t.accepted_by:
            problems.append(f"{where}: accepted risks need accepted_by")
    return problems


def coverage(threats: list[Threat]) -> dict[str, list[str]]:
    """Which OWASP LLM entries the model addresses, and which it does not mention."""
    named = {t.owasp for t in threats if t.owasp}
    return {"covered": sorted(named), "missing": sorted(set(OWASP_LLM_2026) - named)}


def table(threats: list[Threat]) -> str:
    rows = ["| Risk | Id | Threat | STRIDE | OWASP | Status |", "|---|---|---|---|---|---|"]
    for t in sorted(threats, key=lambda t: (-t.risk, t.id)):
        rows.append(
            f"| {t.risk} | {t.id} | {t.title} | {t.stride} | {t.owasp or ''} | {t.status} |"
        )
    return "\n".join(rows)
