"""Prompts are code: versioned files, locked by hash, recorded on every trace.

Changing a prompt changes behaviour as surely as changing code. So each prompt lives in
prompts/<name>.md with a version in its front matter, LOCK.json records the hash of each
version, and a test fails when the text changes without a version bump. Every trace and
eval result records the prompt id, e.g. "draft@v1+3fa2c1d9", so a score is always tied to
the exact words that produced it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import yaml

FOLDER = Path(__file__).resolve().parent / "prompts"
LOCK = FOLDER / "LOCK.json"


@dataclass(frozen=True)
class Prompt:
    name: str
    version: int
    text: str

    @property
    def sha(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()[:8]

    @property
    def id(self) -> str:
        return f"{self.name}@v{self.version}+{self.sha}"


def load(name: str, folder: Path = FOLDER) -> Prompt:
    front, text = (folder / f"{name}.md").read_text().split("\n---\n", 1)
    meta = yaml.safe_load(front.removeprefix("---\n"))
    return Prompt(meta["name"], int(meta["version"]), text.strip())


def lock_problems(folder: Path = FOLDER) -> list[str]:
    """Every prompt whose text no longer matches LOCK.json for its version."""
    lock = json.loads((folder / "LOCK.json").read_text())
    problems = []
    for path in sorted(folder.glob("*.md")):
        prompt = load(path.stem, folder)
        entry = lock.get(prompt.name)
        if entry is None:
            problems.append(f"{prompt.name} is not in LOCK.json")
        elif entry["version"] == prompt.version and entry["sha"] != prompt.sha:
            problems.append(f"{prompt.name} v{prompt.version} changed without a version bump")
        elif entry["version"] != prompt.version:
            problems.append(
                f"{prompt.name} is v{prompt.version} but LOCK.json says "
                f"v{entry['version']}: run tools/lock_prompts.py and the evals"
            )
    return problems


def write_lock(folder: Path = FOLDER) -> None:
    lock = {
        p.stem: {"version": (pr := load(p.stem, folder)).version, "sha": pr.sha}
        for p in sorted(folder.glob("*.md"))
    }
    (folder / "LOCK.json").write_text(json.dumps(lock, indent=1) + "\n")
