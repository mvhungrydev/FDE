import json

import pytest

from triage.tracing import Tracer, latency_summary, load_spans


def test_spans_nest_time_and_record_errors(tmp_path):
    t = [0.0]
    tracer = Tracer(tmp_path / "t.jsonl", clock=lambda: t[0], wall=lambda: 1000.0)
    with tracer.span("triage", ticket="P3-1") as root:
        with tracer.span("llm.classify", prompt="classify@v1+abc") as child:
            t[0] += 0.25
        with pytest.raises(ValueError), tracer.span("tool.get_shipment"):
            t[0] += 0.5
            raise ValueError("boom")
    by = {s.name: s for s in tracer.spans}
    assert [s.name for s in tracer.spans] == ["llm.classify", "tool.get_shipment", "triage"]
    assert child.parent_id == root.span_id and child.trace_id == root.trace_id
    assert by["tool.get_shipment"].status == "error"
    assert by["tool.get_shipment"].attributes["error"] == "ValueError: boom"
    assert by["llm.classify"].duration_ms == 250.0 and by["triage"].duration_ms == 750.0
    assert root.parent_id is None
    assert [s.name for s in load_spans(tmp_path / "t.jsonl")] == [s.name for s in tracer.spans]
    with tracer.span("next"):
        pass
    assert tracer.spans[-1].trace_id != root.trace_id  # a new trace once the old one ends


def test_latency_summary():
    t = [0.0]
    tracer = Tracer(clock=lambda: t[0])
    for ms in [10, 20, 30, 40, 1000]:
        with tracer.span("llm.draft"):
            t[0] += ms / 1000
    summary = latency_summary(tracer.spans)["llm.draft"]
    assert summary["count"] == 5 and summary["p50"] == 30.0 and summary["max"] == 1000.0
    assert 800 < summary["p95"] < 1000  # one slow call dominates the tail
    assert json.dumps(summary)
