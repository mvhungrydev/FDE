import json
import logging

import pytest

from opsview.cost import call_cost
from opsview.logs import JsonFormatter
from opsview.worker import Worker
from tests.conftest import fake_claude, reply

TICKET = {"ticket_id": "P3-0007", "shipment_id": "SH-0006579", "body": "It was late again."}


@pytest.mark.parametrize(
    "model, i, o, c, dollars",
    [
        ("claude-haiku-5-5", 100_000, 0, 0, 0.01),  # at the threshold: base price
        ("claude-sonnet-5-5", 0, 1_000_000, 0, 10.00),
        ("us.anthropic.claude-opus-5-5", 1000, 100, 0, 0.006),
        ("anthropic.claude-sonnet-5-5", 0, 0, 1_000_000, 0.10),
        ("claude-haiku-5-5", 150_000, 1000, 0, 0.0775),  # long-context price
    ],
)
def test_call_cost(model, i, o, c, dollars):
    assert call_cost(model, i, o, c) == pytest.approx(dollars)


def test_unknown_model_has_no_price():
    with pytest.raises(KeyError):
        call_cost("gpt-9", 1, 1)


def worker(telemetry, *replies, lookup=None):
    return Worker(
        telemetry,
        fake_claude(*replies),
        lookup or (lambda sid: {"shipment_id": sid, "days_late": 4}),
    )


def test_one_trace_per_ticket_with_sdk_spans_inside(telemetry):
    w = worker(
        telemetry,
        reply(text="late"),
        reply(model="claude-sonnet-5-5", text="Sorry.", input_tokens=2000, output_tokens=150),
    )
    proposal = w.process(TICKET)
    spans = telemetry.spans.get_finished_spans()
    by_name = {s.name: s for s in spans}
    assert [s.name for s in spans] == [
        "tool.get_shipment",
        "anthropic.messages.create",
        "llm.classify",
        "decide",
        "anthropic.messages.create",
        "llm.draft",
        "triage",
    ]
    root = by_name["triage"]
    assert {s.context.trace_id for s in spans} == {root.context.trace_id}
    assert proposal["trace_id"] == format(root.context.trace_id, "032x")
    assert root.attributes["p3.action"] == "credit" and root.attributes["p3.outcome"] == "ok"
    classify = by_name["llm.classify"]
    sdk = next(s for s in spans if s.parent and s.parent.span_id == classify.context.span_id)
    assert sdk.attributes["gen_ai.request.model"] == "claude-haiku-5-5"
    assert sdk.attributes["gen_ai.usage.input_tokens"] == 1200
    assert "gen_ai.input.messages" not in sdk.attributes  # no content by default
    expected = call_cost("claude-haiku-5-5", 1200, 40) + call_cost("claude-sonnet-5-5", 2000, 150)
    assert root.attributes["p3.cost_usd"] == pytest.approx(expected)
    assert root.resource.attributes["service.version"] == "1.4.0"


def test_failures_are_recorded_and_counted(telemetry):
    def broken(sid):
        raise TimeoutError("shipfast-mcp did not answer")

    with pytest.raises(TimeoutError):
        worker(telemetry, lookup=broken).process(TICKET)
    root = next(s for s in telemetry.spans.get_finished_spans() if s.name == "triage")
    assert root.status.status_code.name == "ERROR" and root.status.description == "TimeoutError"
    assert root.events[0].name == "exception"
    assert root.attributes["p3.outcome"] == "error"


def metric_points(telemetry, name):
    data = telemetry.metric_reader.get_metrics_data()
    for rm in data.resource_metrics:
        for sm in rm.scope_metrics:
            for metric in sm.metrics:
                if metric.name == name:
                    return {tuple(sorted(p.attributes.items())): p for p in metric.data.data_points}
    return {}


def test_metrics_count_outcomes_cost_and_time(telemetry):
    before = metric_points(telemetry, "p3.tickets")
    ok_before = before.get((("outcome", "ok"),))
    w = worker(telemetry, reply(), reply(model="claude-sonnet-5-5", text="x"))
    w.process(TICKET)
    tickets = metric_points(telemetry, "p3.tickets")
    assert tickets[(("outcome", "ok"),)].value == (ok_before.value if ok_before else 0) + 1
    cost = metric_points(telemetry, "p3.llm.cost")
    assert {k for k in cost} >= {
        (("model", "claude-haiku-5-5"), ("step", "classify")),
        (("model", "claude-sonnet-5-5"), ("step", "draft")),
    }
    duration = metric_points(telemetry, "p3.ticket.duration")
    assert duration[(("outcome", "ok"),)].count >= 1


def test_logs_carry_the_trace_id(telemetry):
    record = logging.LogRecord("p3", logging.WARNING, __file__, 1, "credit over %s", (250,), None)
    record.ticket_id = "P3-0007"
    outside = json.loads(JsonFormatter().format(record))
    assert "trace_id" not in outside and outside["message"] == "credit over 250"
    with telemetry.tracer().start_as_current_span("triage") as span:
        inside = json.loads(JsonFormatter().format(record))
    assert inside["trace_id"] == format(span.get_span_context().trace_id, "032x")
    assert inside["ticket_id"] == "P3-0007" and len(inside["span_id"]) == 16
