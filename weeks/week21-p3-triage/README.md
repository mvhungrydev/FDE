# P3 (Week 21): triage — ShipFast's support triage agent

Reads a support ticket, classifies it, looks up the shipment, decides the action **in
code** from ShipFast's policies, drafts a reply that cites those policies, checks it, and
returns a proposal. Actions that policy says need a person (reroutes, credits over $250)
wait for approval. Every step is traced; every prompt is versioned.

## Setup

```bash
uv sync      # needs llmdesk v0.1.0 and shipfast-mcp v0.2.0 on GitHub
uv run pytest -q                         # starter: 20 failed, 1 passed
uv run python -m triage.evaluate --baseline   # once TODOs 1-6 are done: offline baseline
```

## Your TODOs (the scaffold)

| TODO | File | What |
|---|---|---|
| 1 | `policy.py` `credit_for` | the late-delivery credit table |
| 2 | `policy.py` `requires_approval` | which actions wait for a person |
| 3 | `prompts.py` `lock_problems` | prompt text changed without a version bump |
| 4 | `tracing.py` `Tracer.span` | nested, timed spans with error status |
| 5 | `pipeline.py` `decide` | the action, from topic and facts |
| 6 | `evaluate.py` `score` | the metrics ShipFast's head of support cares about |

`solutions/` mirrors `src/`. The scaffold is about a third of P3; the Week 21 tab lists
the rest (live evals and improvement, approvals through your Week 20 graph, the
guardrail tests, the public demo and the results memo).

## Data

- `data/golden.jsonl`: 120 labelled tickets about real shipments in the data, 44 of them
  "hard" (other words, Spanish, misleading keywords) and 12 with injected instructions.
  Labels come from rules in `tools/make_golden.py`, never from a model.
- `data/charges.json`: the freight charge of every shipment (needed for credits).

## Run it

```bash
export ANTHROPIC_API_KEY=...
uv run python -m triage.evaluate --limit 20   # live, 20 tickets first
uv run python -m triage.evaluate              # live, all 120 (~$1-2)
uv run triage run P3-0007                     # one ticket, full proposal
uv run triage queue --limit 20 && uv run triage pending
uv run triage approve P3-0007 --as dana
```

After editing a prompt: bump its `version`, run `python tools/lock_prompts.py`, re-run
the evals, and record the scores against the new prompt id.
