"""Keep secrets out of code, logs and tickets.

Two tools: `scan_tree` finds secrets committed to a repository (run it in CI and before
every bundle), and `ScrubFilter` removes secrets and personal data from log records
before any handler writes them, so a debug log never becomes a breach.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from trustkit.pii import Pseudonymizer, find

SECRETS = {
    "anthropic_key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    "aws_access_key": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "aws_secret_key": re.compile(r"(?i)aws_secret_access_key\s*[=:]\s*['\"]?[A-Za-z0-9/+=]{40}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |)PRIVATE KEY-----"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
}
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache"}
ALLOW_MARK = "trustkit: allow"  # put this on a line holding a deliberate fake


def scrub(text: str) -> str:
    for kind, pattern in SECRETS.items():
        text = pattern.sub(f"[{kind}]", text)
    for f in reversed(find(text)):
        text = text[: f.start] + f"[{f.kind.lower()}]" + text[f.end :]
    return text


class ScrubFilter(logging.Filter):
    """Attach to handlers: every record leaves with secrets and personal data removed."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        record.msg, record.args = scrub(message), None
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = scrub(record.exc_text)
        return True


@dataclass(frozen=True)
class Leak:
    path: str
    line: int
    kind: str


def scan_tree(root: Path) -> list[Leak]:
    """Every secret in text files under root, skipping tool folders and allowed lines."""
    leaks: list[Leak] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or SKIP_DIRS & set(path.relative_to(root).parts):
            continue
        try:
            lines = path.read_text().splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(lines, 1):
            if ALLOW_MARK in line:
                continue
            for kind, pattern in SECRETS.items():
                if pattern.search(line):
                    leaks.append(Leak(path.relative_to(root).as_posix(), number, kind))
    return leaks


__all__ = ["Leak", "Pseudonymizer", "ScrubFilter", "scan_tree", "scrub"]
