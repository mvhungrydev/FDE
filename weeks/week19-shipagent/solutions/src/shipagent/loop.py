"""The agent loop, by hand: ask the model, run the tools it asks for, repeat, and stop
for a reason you can name.

    state = await Agent(claude, ledger, mcp).run("Which CRM-00579 shipments are late?")
    state.status, state.stop_reason, state.answer, state.steps
"""

from __future__ import annotations

import json  # noqa: F401 - used in TODO 3
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import anthropic
from llmdesk.client import SMART_MODEL, complete, estimate_prompt_tokens
from llmdesk.costs import Ledger, worst_case
from mcp import Client
from shipfast_mcp.bridge import anthropic_tools, call_as_tool_result  # noqa: F401 - TODO 5

from shipagent.budget import Budget, BudgetExceeded
from shipagent.memory import notes_section, trim_tool_results
from shipagent.state import RunState, Step

SYSTEM = """You are ShipFast's operations assistant. You answer questions from ShipFast staff
by using the tools; you never guess ids, dates or statuses.

How to work:
- Plan briefly, then act. Prefer one well-chosen tool call over several speculative ones.
- When you learn a fact you will need later (a customer key, a shipment id, a count),
  save it with write_note: old tool results are trimmed from your context.
- If a tool returns an error, read it and change what you do. Do not repeat a failing call.
- Only use hold_shipment when the user explicitly asks to hold a shipment.
- When you have the answer, or cannot get it, call finish. Name the ids your answer rests
  on. If something blocked you, say what."""

FINISH = {
    "name": "finish",
    "description": "End the task. Call this exactly once, when you have the answer or know "
    "you cannot get it.",
    "input_schema": {
        "type": "object",
        "properties": {
            "answer": {
                "type": "string",
                "description": "The answer for the user, with the ids it rests on.",
            },
            "complete": {"type": "boolean", "description": "False if something blocked you."},
        },
        "required": ["answer", "complete"],
    },
}
WRITE_NOTE = {
    "name": "write_note",
    "description": "Save one short fact you will need later. Notes stay visible for the whole "
    "task; tool results do not.",
    "input_schema": {
        "type": "object",
        "properties": {"note": {"type": "string"}},
        "required": ["note"],
    },
}
NUDGE = (
    "You replied without calling a tool. If you are done, call finish with your answer; "
    "otherwise call the next tool."
)
CUT_OFF = "Your last reply was cut off. Continue, more briefly."
MAX_RESULT_CHARS = 6000


def add_user_text(messages: list[dict[str, Any]], text: str) -> None:
    """Add text for the model, keeping user and assistant turns alternating."""
    last = messages[-1] if messages else None
    if last is not None and last["role"] == "user":
        content = last["content"]
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content
        last["content"] = [*blocks, {"type": "text", "text": text}]
    else:
        messages.append({"role": "user", "content": text})


@dataclass
class AgentConfig:
    model: str = SMART_MODEL
    max_tokens: int = 4000
    keep_results: int = 3  # tool results kept whole; older ones are trimmed
    loop_threshold: int = 3  # the same failing call this many times = stuck
    budget: Callable[[], Budget] = Budget


@dataclass
class Agent:
    claude: anthropic.Anthropic
    ledger: Ledger
    mcp: Client
    config: AgentConfig = field(default_factory=AgentConfig)

    async def run(self, goal: str) -> RunState:
        state = RunState(goal=goal, messages=[{"role": "user", "content": goal}])
        tools = await anthropic_tools(self.mcp) + [WRITE_NOTE, FINISH]
        budget = self.config.budget()
        tool_counts: Counter[str] = Counter()
        failures: Counter[str] = Counter()  # noqa: F841 - used in TODO 3
        nudged = cut_off = False  # noqa: F841 - used in TODO 2

        while True:
            trim_tool_results(state.messages, keep_last=self.config.keep_results)
            request = {
                "model": self.config.model,
                "max_tokens": self.config.max_tokens,
                "system": SYSTEM + notes_section(state.notes),
                "tools": tools,
                "messages": state.messages,
            }
            try:
                budget.check(
                    model_calls=state.model_calls,
                    spent=state.cost,
                    next_call_worst_case=worst_case(
                        self.config.model, estimate_prompt_tokens(request), self.config.max_tokens
                    ),
                    tool_counts=dict(tool_counts),
                )
            except BudgetExceeded as exc:
                return state.stop("stopped", exc.limit)
            try:
                reply = complete(self.claude, self.ledger, purpose="agent", **request)
            except anthropic.APIError as exc:  # the SDK has already retried
                return state.stop("failed", f"api_error: {type(exc).__name__}")
            message = reply.message
            state.steps.append(
                Step(
                    "model",
                    self.config.model,
                    output=reply.text[:500],
                    cost=reply.cost,
                    seconds=reply.seconds,
                )
            )
            state.messages.append({"role": "assistant", "content": message.content})

            if message.stop_reason == "refusal":
                return state.stop("failed", "refusal")
            if message.stop_reason == "model_context_window_exceeded":
                return state.stop("failed", "context_window")
            if message.stop_reason == "max_tokens":
                if cut_off:
                    return state.stop("failed", "max_tokens")
                cut_off = True
                if any(b.type == "tool_use" for b in message.content):
                    state.messages.pop()  # a cut-off tool call cannot be run
                add_user_text(state.messages, CUT_OFF)
                continue
            if message.stop_reason != "tool_use":  # end_turn: text but no finish
                if nudged:
                    return state.stop("done", "no_finish", answer=reply.text)
                nudged = True
                add_user_text(state.messages, NUDGE)
                continue

            results = []
            for block in message.content:
                if block.type != "tool_use":
                    continue
                if block.name == "finish":
                    status = "done" if block.input.get("complete", True) else "stopped"
                    state.steps.append(Step("tool", "finish", dict(block.input)))
                    return state.stop(
                        status,
                        "finished" if status == "done" else "blocked",
                        answer=block.input.get("answer", ""),
                    )
                tool_counts[block.name] += 1
                result = await self.run_tool(state, block)
                results.append(result)
                key = f"{block.name}:{json.dumps(block.input, sort_keys=True)}"
                if result.get("is_error"):
                    failures[key] += 1
                    if failures[key] >= self.config.loop_threshold:
                        state.messages.append({"role": "user", "content": results})
                        return state.stop("stopped", "loop")
            state.messages.append({"role": "user", "content": results})

    async def run_tool(self, state: RunState, block: Any) -> dict[str, Any]:
        """One tool call -> one tool_result block. Never raises: every failure becomes an
        error result the model can read."""
        step = Step("tool", block.name, dict(block.input))
        if block.name == "write_note":
            note = str(block.input.get("note", "")).strip()[:300]
            state.notes.append(note)
            result: dict[str, Any] = {
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": "noted",
            }
        else:
            try:
                result = await call_as_tool_result(self.mcp, block)
            except Exception as exc:  # noqa: BLE001 - a broken tool must not end the run
                result = {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "is_error": True,
                    "content": f"the tool failed ({type(exc).__name__}: {exc}); try "
                    "another approach or finish and say what blocked you",
                }
        content = result["content"]
        if isinstance(content, str) and len(content) > MAX_RESULT_CHARS:
            result["content"] = (
                content[:MAX_RESULT_CHARS]
                + f"\n[cut: {len(content)} characters in all; ask for less]"
            )
        step.output, step.is_error = str(result["content"])[:500], bool(result.get("is_error"))
        state.steps.append(step)
        return result
