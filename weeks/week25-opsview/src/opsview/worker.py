"""An instrumented triage worker: one trace per ticket, metrics for every outcome.

This is P3's pipeline shape with the business logic stubbed, so the telemetry is the
point. Copy the instrumentation into your P3 pipeline (Exercise 2.1).

    triage (root span: ticket id, topic, action, outcome, cost)
      +-- tool.get_shipment
      +-- llm.classify        (the Anthropic SDK adds its own anthropic.messages.create
      +-- decide               child span with gen_ai.* attributes and token usage)
      +-- llm.draft
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from opentelemetry.trace import Status, StatusCode  # noqa: F401 - used in TODO 2

from opsview.cost import call_cost
from opsview.telemetry import Telemetry


@dataclass
class Worker:
    telemetry: Telemetry
    claude: Any  # an Anthropic client (or Bedrock client)
    lookup: Callable[[str], dict[str, Any]]  # shipment id -> facts
    classify_model: str = "claude-haiku-5-5"
    draft_model: str = "claude-sonnet-5-5"
    clock: Callable[[], float] = time.monotonic
    _instruments: dict[str, Any] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        meter = self.telemetry.meter()
        self._instruments = {
            "tickets": meter.create_counter(
                "p3.tickets", unit="{ticket}", description="Tickets processed, by outcome"
            ),
            "duration": meter.create_histogram(
                "p3.ticket.duration", unit="s", description="Time to a proposal"
            ),
            "cost": meter.create_counter(
                "p3.llm.cost", unit="USD", description="Model spend, by model and step"
            ),
        }

    def _llm(self, step: str, model: str, prompt: str) -> tuple[str, float]:
        tracer = self.telemetry.tracer()
        with tracer.start_as_current_span(f"llm.{step}") as span:
            reply = self.claude.messages.create(
                model=model, max_tokens=400, messages=[{"role": "user", "content": prompt}]
            )
            usage = reply.usage
            cost = call_cost(
                model,
                usage.input_tokens,
                usage.output_tokens,
                getattr(usage, "cache_read_input_tokens", 0) or 0,
            )
            span.set_attribute("p3.cost_usd", cost)
            self._instruments["cost"].add(cost, {"model": model, "step": step})
            return reply.content[0].text, cost

    def process(self, ticket: dict[str, Any]) -> dict[str, Any]:
        """One ticket -> one proposal, with a trace and metrics whatever happens."""
        # TODO 2: root span with ticket attributes; child spans per step; on any error
        raise NotImplementedError("TODO 2")
