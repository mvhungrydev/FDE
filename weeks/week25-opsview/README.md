# Week 25: opsview — observability and reliability for P3

OpenTelemetry traces from ticket to proposal (with the Anthropic SDK's own spans nested
inside), metrics for outcomes, time and model spend, JSON logs that carry the trace id,
SLOs with burn-rate alerts, and a canary decision that weighs quality and cost as well as
errors and latency.

## Setup

```bash
uv sync
uv run pytest -q          # starter: 17 failed, 1 passed
```

Everything runs in memory: spans and metrics go to in-memory exporters, Claude is a fake
HTTP transport, and SLO tests use generated traffic.

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `cost.py` `call_cost` | dollars per call, any model id form, Haiku's long-context price |
| 2 | `worker.py` `Worker.process` | one trace per ticket, errors recorded, outcomes counted |
| 3 | `logs.py` `JsonFormatter.format` | JSON logs with trace and span ids |
| 4 | `slo.py` `burn_rate` | how fast the error budget is going |
| 5 | `slo.py` `alerts` | multiwindow, multi-burn-rate alerts |
| 6 | `canary.py` `decide` | promote, wait or roll back |

`solutions/` mirrors `src/`. `deploy/collector.yaml` is a starting collector config for
ECS (not run by the author: check it against your collector build).
