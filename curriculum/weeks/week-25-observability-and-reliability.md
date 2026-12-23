# Week 25 — Observability and reliability

**Phase 4 · Week 25 of 30 · about 13 hours**

P3 now runs in the customer’s account, behind private endpoints, with security controls a reviewer can check. The next question comes from whoever is on call: when something goes wrong at 2 a.m., how do they find out, and how do they see what happened? For an AI system there is a second question that ordinary monitoring misses: what if nothing *errors*, but answers get worse or costs double?

This week you build **opsview**: OpenTelemetry tracing for P3 from ticket to proposal, metrics for outcomes, time and spend, logs you can join to traces, SLOs with alerts that page only for real trouble, and a canary release rule that weighs quality and cost alongside errors and latency. The curriculum deliverable is **dashboards and alerts for P3**.

In Week 21 you wrote your own small tracer to learn the shape. This week you use the standard.

**By the end of the week you can:**

- instrument a Python service with OpenTelemetry traces and metrics, and send them through a collector
- read the spans the Anthropic SDK emits by itself, and nest them under your own
- put trace ids in every log line
- write SLOs for an LLM system and alert on error-budget burn rate
- release a prompt or model change to a slice of traffic and decide by rule whether to promote or roll back

**Versions used.** OpenTelemetry Python 1.46.2 and the Anthropic Python SDK 2.24.0 (December 2026).

**Starter pack:** `week25-opsview.zip` (sent in our chat). The starter shows **17 failed, 1 passed**.

---

## Lesson 1 — OpenTelemetry in one page

OpenTelemetry (OTel) is the vendor-neutral standard for three signals: **traces** (a request’s path as nested spans), **metrics** (counters, histograms, gauges) and **logs**. Your code uses the OTel API; an SDK processes the data; an exporter sends it, usually as OTLP to a **collector**, which batches, filters and forwards it to wherever the customer looks: AWS X-Ray and CloudWatch, Datadog, Grafana, Honeycomb. Swapping the backend changes the collector’s configuration, not your code.

Every signal carries a **resource**: which service, which version, which environment. `telemetry.setup()` sets `service.name`, `service.version` and `deployment.environment.name`, and `test_one_trace_per_ticket_with_sdk_spans_inside` checks that the version reaches the spans, because “which version was running?” is the first question in every incident review.

`deploy/collector.yaml` is a starting point for a collector next to P3 on ECS: OTLP in on localhost, traces out to X-Ray, metrics out to CloudWatch through the Week 23 endpoints, and a processor that deletes prompt and reply text from spans as a second line of defence. I could not run a collector here, so check its component names against the collector build you use.

---

## Lesson 2 — Tracing an LLM pipeline

One trace per ticket. The root span, `triage`, carries what you will filter on later: the ticket id, topic, action, outcome and cost. Child spans cover each step: `tool.get_shipment`, `llm.classify`, `decide`, `llm.draft`.

### The SDK traces itself

The Anthropic Python SDK creates a span for every API call through the global OTel tracer provider. I captured one with an in-memory exporter: a client span named `anthropic.messages.create` with `gen_ai.provider.name`, `gen_ai.operation.name: chat`, the requested and returned model, `max_tokens`, the HTTP route and status, the stop reason, and token usage (`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, cache reads). It does **not** include prompt or reply text unless you configure it to, and `open_telemetry=False` on the client turns the spans off. Because the SDK uses the current context, its span nests under your `llm.classify` span with no extra code.

The `gen_ai.*` attribute names come from OpenTelemetry’s GenAI semantic conventions, which are still in *development*, not stable, and which moved into their own repository in June 2026. Expect names to change, and do not build an alert that a rename can silently break: alert on your own `p3.*` attributes and metrics, and use the `gen_ai.*` ones for exploring.

### Errors in the trace

When a step fails, the root span records the exception as an event, gets status `ERROR`, and the outcome counter gets `outcome="error"`, before the exception continues. `test_failures_are_recorded_and_counted` checks all three. A trace that stops at the failing step and says nothing is the most common gap in real instrumentation.

### Exercise 2.1 — TODO 1 and TODO 2, then P3

Implement `call_cost()` and `Worker.process()`. Then instrument your real P3 pipeline the same way (replacing Week 21’s tracer), and send a day’s evaluation run through a local collector into Jaeger or Grafana Tempo running in Docker. Find your slowest ticket and explain its trace.

- Hint

  Put the counter and histogram updates in a `finally` block so they run on success and failure alike. Set the outcome to `"error"` before the `try`, and change it to `"ok"` only at the very end.

---

## Lesson 3 — Metrics and the cost dashboard

Three instruments cover what ShipFast’s managers will ask about:

| Metric | Type | Attributes | Answers |
| --- | --- | --- | --- |
| `p3.tickets` | counter | outcome | how many, how many failed |
| `p3.ticket.duration` | histogram (seconds) | outcome | how long, at p50 and p95 |
| `p3.llm.cost` | counter (USD) | model, step | what it costs, and which step costs most |

Cost is computed from the usage on each response, at the prices on Anthropic’s pricing page in December 2026: Haiku 5.5 at $0.10 input and $0.50 output per million tokens (with a higher tier for prompts over 100,000 tokens), Sonnet 5.5 at $2 and $10, Opus 5.5 at $4 and $20, and cache reads at $0.01, $0.10 and $0.20 per million respectively. `call_cost()` accepts API and Bedrock model ids. Prices change, so the dashboard should show the date its price table was checked.

Keep metric attributes low-cardinality. `model` and `step` have a handful of values; a ticket id would create a time series per ticket and an unpleasant bill from your metrics backend. Ticket ids belong on spans and logs.

### The dashboard

Build one CloudWatch (or Grafana) dashboard for P3 with six panels: tickets per hour by outcome; p50 and p95 time to proposal; cost per ticket per day, with the monthly projection at ShipFast’s volume; cost by step; error budget remaining (Lesson 4); and the canary comparison during a release (Lesson 5). Each panel answers a question someone will actually ask; if you cannot name the question, drop the panel.

---

## Lesson 4 — SLOs and alerts that respect sleep

An **SLO** states what good enough means, from the user’s side: for P3, “99% of tickets get a proposal without error, over 30 days”, “95% of tickets get a proposal within 8 seconds” and, specific to AI, “action accuracy on the daily golden sample stays at or above 95%”. The 1% a 99% objective leaves over is the **error budget**: the failures you can afford.

A **burn rate** says how fast you are spending it. A burn rate of 1 spends exactly the budget over the window; 14.4 kept up for an hour spends 2% of a 30-day budget. The method in Google’s SRE Workbook alerts on burn rate over two windows at once: a long one proving the problem is big enough to matter, and a short one proving it is still happening. `slo.RULES` uses the Workbook’s starting values: page at 14.4× over 1 hour and 5 minutes, page at 6× over 6 hours and 30 minutes, ticket at 1× over 3 days and 6 hours.

The tests show why both windows matter:

- 20% errors for an hour: a page, as it should be.
- 200 errors between 10 and 20 minutes ago, against three days of healthy traffic: the 1-hour window burns above 14.4×, but the 5-minute window is clean, so nobody is woken for a problem that has already stopped.
- About 2% errors, steadily, for three days: a ticket, not a page. It matters, but it can wait for the morning.

### Exercise 4.1 — TODO 4 and TODO 5

Implement `burn_rate()` and `alerts()`. Then write P3’s three SLOs, with the reason for each number, and turn the rules into CloudWatch alarms (metric math over your `p3.tickets` counter) or Prometheus alert rules.

---

## Lesson 5 — Canary releases and rollback

A new P3 version (a new prompt, a different model, a code change) goes to a slice of traffic first, a **canary**, while the current version handles the rest. `canary.decide()` compares them and returns one of three answers:

- **rollback** as soon as any limit is broken, even with little data: error rate up by more than half a percentage point, p95 latency up by more than 25%, cost per ticket up by more than 20%, or golden-set accuracy down by more than 2 points.
- **wait** while there is too little data (fewer than 200 tickets or 50 golden runs).
- **promote** when everything holds.

The golden runs are the AI-specific part. A prompt change can keep every request “successful” while quietly picking the wrong action, so the canary also triages a sample of golden-set tickets in shadow, and its accuracy is compared with the current version’s. `test_canary_rolls_back_on_any_breach_even_early` shows a canary with no errors at all being rolled back for doubling the cost, and another for dropping accuracy from 95% to 83%.

Rollback has to be boring: one command that points traffic back at the previous version, which is still deployed. On ECS that is the previous task definition revision; for a prompt-only change, it is the previous prompt id from Week 21’s lock file. You practise it for real in Week 26.

### Exercise 5.1 — TODO 6 and TODO 3

Implement `decide()` and the JSON log formatter. Then write the release checklist for a P3 prompt change: what runs before the canary (evals in CI), the canary’s size and duration, who watches, the exact rollback command, and what gets written down afterwards.

---

## Build — in stages

| Stage | You do | Done when |
| --- | --- | --- |
| 1 | Unzip, `uv sync`, run the tests | 17 failed, 1 passed |
| 2 | TODO 1–3: cost, worker, logs | `test_tracing.py` passes |
| 3 | TODO 4–6: SLOs, alerts, canary | all 18 tests pass |
| 4 | Instrument P3 with OTel (replace Week 21’s tracer); run Jaeger or Tempo locally through a collector | a screenshot of one ticket’s trace with the SDK spans nested inside |
| 5 | Deploy the collector next to P3 in the customer account; traces in X-Ray, metrics in CloudWatch | data visible in both |
| 6 | Build the six-panel dashboard and the SLO alarms | dashboard JSON or Terraform committed |
| 7 | Run a canary of a prompt change: shadow golden runs, the decision, a rollback | the release checklist, filled in, in `docs/week25.md` |
| 8 | Push as `opsview`, tag `v0.1.0` | CI green |

---

## Role-play — “why didn’t anyone notice?”

Message me **“Start Week 25 role-play”**. I play Janelle Okoro, ShipFast’s head of support (Week 21). Last Tuesday, after a model change, P3 escalated almost every billing ticket to review for six hours. Nothing errored, nobody was paged, and her team found out from a backlog. She wants to know how this happened and why it won’t happen again.

Your goals:

- explain, without jargon, why “no errors” did not mean “working”
- show which signal would have caught it (action mix, golden accuracy, a canary) and how quickly
- agree which numbers she wants to see each morning, and which should wake someone up
- leave with an agreed release process for model and prompt changes

---

## Decomposition case — the alert storm

An AI platform team gets 140 alerts a week. Most are “latency above 5 s” or “error rate above 1%”, firing for a minute or two and clearing on their own. The on-call engineers have muted the channel. Last month a real outage (the model provider’s endpoint unreachable through a broken VPC endpoint for 3 hours) was spotted by a customer.

Write a one-page plan:

1. What is wrong with the current alerts, in terms of this week’s lessons?
2. Propose SLOs and burn-rate alerts for this platform; say which go to a pager and which to a ticket queue.
3. Which synthetic check (a preflight-style probe from Week 23, run every minute) would have caught the VPC endpoint outage first?
4. How will you know in a month that the new alerts are better?

Message me **“Review my Week 25 case”** with your answer.

---

## Writing task — the on-call guide

Write P3’s on-call guide (two pages): what the dashboard panels mean, each alert and the first three things to check when it fires, how to find a ticket’s trace from a support complaint (ticket id → logs → trace id → trace), how to roll back, and whom to call. Week 26 turns it into tested runbooks.

---

## Done when

- [ ] All 18 tests pass, ruff is clean, CI is green, `v0.1.0` tagged
- [ ] P3 emits OTel traces and metrics in the customer account, with the SDK’s spans nested under yours, and no prompt text in any span
- [ ] The dashboard and SLO alarms exist as code
- [ ] A canary of a prompt change ran, with a rule-based decision and a rollback you performed
- [ ] You can explain, without notes, why burn-rate alerts use two windows
- [ ] Role-play done, case reviewed, on-call guide written

**Next week:** the Phase 4 project, P4: everything in the customer account by Terraform, traces from ticket to approved action, a rollback you have actually run, incident drills, and a recorded architecture walkthrough.
