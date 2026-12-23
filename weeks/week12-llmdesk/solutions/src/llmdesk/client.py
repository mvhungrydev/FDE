"""One way in to the model: budgeted, timed, costed, logged.

The SDK already retries 429, 529 and 5xx with backoff (max_retries) and honours
retry-after. Don't wrap it in a second retry loop: you'd multiply the waits.
What the SDK doesn't do is know your budget, your purpose or your costs.
"""

from __future__ import annotations

import logging
import os
import time  # noqa: F401 - used in TODOs 3 and 4
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import anthropic
import httpx2

from llmdesk.costs import Ledger, worst_case

log = logging.getLogger("llmdesk")

FAST_MODEL = os.environ.get("LLMDESK_FAST_MODEL", "claude-haiku-5-5")
SMART_MODEL = os.environ.get("LLMDESK_SMART_MODEL", "claude-sonnet-5-5")


def make_client(
    *, http_client: httpx2.Client | None = None, base_url: str | None = None, max_retries: int = 3
) -> anthropic.Anthropic:
    """Reads ANTHROPIC_API_KEY from the environment. Never put a key in code."""
    return anthropic.Anthropic(
        max_retries=max_retries,
        timeout=httpx2.Timeout(60.0, connect=5.0),  # long answers take a while; connects don't
        http_client=http_client,
        base_url=base_url,
        api_key=os.environ.get("ANTHROPIC_API_KEY") or ("test" if http_client else None),
    )


@dataclass(frozen=True)
class Reply:
    text: str
    message: Any  # the SDK's Message, for tool_use blocks and stop_reason
    cost: float
    seconds: float


def estimate_prompt_tokens(request: dict[str, Any]) -> int:
    """A cheap, deliberately generous guess (about 3.5 characters per token).

    `client.messages.count_tokens` gives the exact number, but it is another HTTP
    call. Use it when a prompt is near a price tier or a context limit.
    """
    chars = len(str(request.get("system", ""))) + len(str(request["messages"]))
    chars += len(str(request.get("tools", "")))
    return int(chars / 3.5) + 50


def complete(client: anthropic.Anthropic, ledger: Ledger, *, purpose: str, **request: Any) -> Reply:
    """messages.create with a budget check before and cost accounting after."""
    model = request["model"]
    ledger.check(worst_case(model, estimate_prompt_tokens(request), request["max_tokens"]))
    started = time.monotonic()
    message = client.messages.create(**request)
    seconds = time.monotonic() - started
    dollars = ledger.record(model, message.usage, purpose, seconds)
    log.info(
        "%s %s in=%d out=%d $%.5f %.2fs",
        purpose,
        model,
        message.usage.input_tokens,
        message.usage.output_tokens,
        dollars,
        seconds,
    )
    text = "".join(block.text for block in message.content if block.type == "text")
    return Reply(text=text, message=message, cost=dollars, seconds=seconds)


def stream(
    client: anthropic.Anthropic,
    ledger: Ledger,
    *,
    purpose: str,
    on_text: Callable[[str], None],
    **request: Any,
) -> Reply:
    """Like complete(), but hands each piece of text to on_text as it arrives.

    Usage only arrives at the end of a stream, so cost is recorded then. If the
    caller stops early (Ctrl-C), we still record what the partial answer cost.
    """
    model = request["model"]
    ledger.check(worst_case(model, estimate_prompt_tokens(request), request["max_tokens"]))
    started = time.monotonic()
    with client.messages.stream(**request) as response:
        try:
            for piece in response.text_stream:
                on_text(piece)
        finally:
            seconds = time.monotonic() - started
            snapshot = response.current_message_snapshot
            dollars = ledger.record(model, snapshot.usage, purpose, seconds)
        message = response.get_final_message()
    text = "".join(block.text for block in message.content if block.type == "text")
    return Reply(text=text, message=message, cost=dollars, seconds=seconds)
