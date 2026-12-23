"""Keep the context small: trim old tool results, keep notes.

Every model call re-sends the whole conversation. Ten tool results of 2,000 characters
each are 20,000 characters on every later turn, paid for every time, and they push the
goal further from the model's attention. Two remedies, both used here:

1. Trim: replace old tool results with a short stub. The model can call the tool again.
2. Notes: a `write_note` tool lets the agent keep the few facts that matter. Notes go in
   the system prompt, so they survive trimming.

The API offers the same ideas server-side (context editing, compaction). Writing them
once by hand is how you learn what they trade away.
"""

from __future__ import annotations

from typing import Any

STUB = "[trimmed: {n} characters. Call the tool again if you need this.]"


def _result_blocks(message: dict[str, Any]) -> list[dict[str, Any]]:
    if message["role"] != "user" or isinstance(message["content"], str):
        return []
    return [b for b in message["content"] if isinstance(b, dict) and b.get("type") == "tool_result"]


def trim_tool_results(
    messages: list[dict[str, Any]], keep_last: int = 3, min_chars: int = 300
) -> int:
    """Stub out tool results older than the last `keep_last` results, if longer than
    min_chars. Changes `messages` in place; returns how many characters were removed.
    Error results are kept: they explain why the agent changed course."""
    # TODO 4: walk results newest first; skip the newest keep_last; stub long, ok ones
    raise NotImplementedError("TODO 4")


def notes_section(notes: list[str], limit: int = 20) -> str:
    if not notes:
        return ""
    shown = notes[-limit:]
    return "\n\nYour notes so far (from write_note):\n" + "\n".join(f"- {n}" for n in shown)
