# Week 19: shipagent — an agent loop from scratch

An agent for ShipFast's operations team that uses your shipfast-mcp server's tools,
written with no framework: state, memory, stopping rules, error recovery and budgets.

## Setup

```bash
uv sync      # needs llmdesk v0.1.0 (Week 12) and shipfast-mcp v0.2.0 (Week 18) on GitHub
uv run pytest -q             # starter: 19 failed, 2 passed
```

Change `[tool.uv.sources]` if your repos live elsewhere. The tests use a scripted fake
Claude (`tests/fakeapi.py`) and the real MCP server in-process, so they cost nothing.

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `budget.py` `check` | steps, money (before spending it), time, calls per tool |
| 2 | `loop.py` `run` | what each `stop_reason` means for the run |
| 3 | `loop.py` `run` | spot the same failing call repeating, and stop |
| 4 | `memory.py` `trim_tool_results` | stub out old tool results, keep errors |
| 5 | `loop.py` `run_tool` | local tools, MCP tools, and failures as error results |

`solutions/` mirrors `src/`.

## Run it for real

```bash
export ANTHROPIC_API_KEY=...
uv run shipagent "How many of Caddo Ceramics' shipments are in exception?"
uv run python -m shipagent.evals        # the 10 tasks in data/tasks.jsonl (~$1-3)
```

Runs are saved as JSON in `runs/`: every model call and tool call, with costs.
Holds are confirmed in the terminal; evals always decline them.
