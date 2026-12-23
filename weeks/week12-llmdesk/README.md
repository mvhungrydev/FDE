# llmdesk: Week 12 starter

ShipFast wants its first LLM feature: classify every support ticket (topic and
priority), then draft a reply that looks shipments up instead of guessing. You'll
build it the way production code calls a model: budgeted, costed, streamed, with
tool use, prompt caching, and an eval you can rerun offline for free.

## Setup (Mac or WSL)

```bash
uv sync
uv run pytest -q          # starter: 31 failed, 5 passed (no API key needed)
```

The tests run against `tests/fakeapi.py`, a fake Claude API that returns the real
response formats. For the live parts you need an Anthropic API key with a few
dollars of credit: `export ANTHROPIC_API_KEY=sk-ant-...` (never commit it).

## Your eight TODOs

| TODO | File | What |
| --- | --- | --- |
| 1 | `costs.py` `cost` | price uncached, cache-write, cache-read and output tokens; pick the tier |
| 2 | `costs.py` `Ledger.check` | refuse calls that could break the daily budget |
| 3 | `client.py` `complete` | budget check, call, cost accounting |
| 4 | `client.py` `stream` | stream text out; record cost even if stopped early |
| 5 | `tools.py` `run_tool_loop` | the tool-use loop (thinking blocks go back unchanged) |
| 6 | `triage.py` `parse_classification` | strict parsing of the model's two lines |
| 7 | `evals.py` `run_eval` | accuracy, confusions, cost, latency, misses |
| 8 | `cassette.py` `request_key` | stable hash of a request, for record and replay |

`solutions/` mirrors the repo: copy a file over to check your work.

## Live commands (need ANTHROPIC_API_KEY)

```bash
uv run llmdesk ask "Explain demurrage in two sentences"
uv run llmdesk triage "Where is SH-0007147? It was due yesterday and our line is waiting."
uv run llmdesk eval --prompt v1 --record      # about $0.01; saves cassettes/
uv run llmdesk eval --prompt v2 --record
uv run llmdesk eval --prompt v2               # replay: offline, free, identical
uv run llmdesk costs
```
