"""The answer set: questions, references, what each system answered, and human labels."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

NO_ANSWER = "I can't find that in ShipFast's documents."
SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}


@dataclass(frozen=True)
class Row:
    id: str
    system: str
    question: str
    kind: str
    reference: str
    answer: str
    contexts: list[dict[str, str]]
    human: dict[str, Any]

    @property
    def abstained(self) -> bool:
        return self.answer.startswith(NO_ANSWER)

    @property
    def answerable(self) -> bool:
        return self.kind != "unanswerable"


def load_rows(path: str | Path, system: str | None = None) -> list[Row]:
    rows = [Row(**json.loads(line)) for line in Path(path).read_text().splitlines() if line]
    return [r for r in rows if system is None or r.system == system]
