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
        # record it on the span, set ERROR status, count outcome="error" and re-raise
        tracer = self.telemetry.tracer()
        started = self.clock()
        outcome = "error"
        with tracer.start_as_current_span("triage") as root:
            root.set_attribute("p3.ticket.id", ticket["ticket_id"])
            try:
                with tracer.start_as_current_span("tool.get_shipment") as span:
                    span.set_attribute("p3.shipment.id", ticket["shipment_id"])
                    facts = self.lookup(ticket["shipment_id"])
                topic, c1 = self._llm("classify", self.classify_model, ticket["body"])
                with tracer.start_as_current_span("decide") as span:
                    action = (
                        "credit" if topic == "late" and facts.get("days_late", 0) >= 3 else "none"
                    )
                    span.set_attribute("p3.action", action)
                reply, c2 = self._llm("draft", self.draft_model, f"{ticket['body']}\n{facts}")
                outcome = "ok"
                root.set_attributes(
                    {
                        "p3.topic": topic,
                        "p3.action": action,
                        "p3.outcome": outcome,
                        "p3.cost_usd": c1 + c2,
                    }
                )
                return {
                    "ticket_id": ticket["ticket_id"],
                    "topic": topic,
                    "action": action,
                    "reply": reply,
                    "cost": c1 + c2,
                    "trace_id": format(root.get_span_context().trace_id, "032x"),
                }
            except Exception as exc:
                root.record_exception(exc)
                root.set_status(Status(StatusCode.ERROR, type(exc).__name__))
                root.set_attribute("p3.outcome", outcome)
                raise
            finally:
                self._instruments["tickets"].add(1, {"outcome": outcome})
                self._instruments["duration"].record(self.clock() - started, {"outcome": outcome})
