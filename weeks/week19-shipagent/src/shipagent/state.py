"""Everything about one run, in one object you can save, reload and read.

An agent you cannot inspect afterwards is an agent you cannot debug or evaluate.
The trajectory (every model call and tool call, in order) is the record.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

Status = Literal["running", "done", "stopped", "failed"]


@dataclass
class Step:
    kind: Literal["model", "tool"]
    name: str  # model name, or tool name
    input: dict[str, Any] = field(default_factory=dict)
    output: str = ""  # tool result text (shortened), or the model's text
    is_error: bool = False
    cost: float = 0.0
    seconds: float = 0.0


@dataclass
class RunState:
    goal: str
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: Status = "running"
    stop_reason: str | None = None  # finished | no_finish | max_steps | budget | loop | ...
    answer: str | None = None
    notes: list[str] = field(default_factory=list)  # the agent's working memory
    messages: list[dict[str, Any]] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)

    @property
    def cost(self) -> float:
        return round(sum(s.cost for s in self.steps), 6)

    @property
    def model_calls(self) -> int:
        return sum(1 for s in self.steps if s.kind == "model")

    def tool_calls(self) -> list[Step]:
        return [s for s in self.steps if s.kind == "tool"]

    def stop(self, status: Status, reason: str, answer: str | None = None) -> RunState:
        self.status, self.stop_reason = status, reason
        if answer is not None:
            self.answer = answer
        return self

    def save(self, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{self.run_id}.json"
        body = asdict(self) | {"cost": self.cost}
        path.write_text(json.dumps(body, indent=1, default=_plain))
        return path


def _plain(value: Any) -> Any:
    """SDK content blocks (thinking, tool_use...) -> plain dicts for JSON."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    raise TypeError(f"cannot save {type(value).__name__}")
