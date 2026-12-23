# Week 20: shipgraph — the agent on a framework

ShipFast's ops agent rebuilt on LangGraph: a router, a read-only agent with a
policy-expert sub-agent, a hold workflow that waits for a person's approval, guardrails
on every answer, checkpointed runs that survive a restart, and trajectory evals.

## Setup

```bash
uv sync      # needs llmdesk v0.1.0 and shipfast-mcp v0.2.0 on GitHub
uv run pytest -q             # starter: 20 failed, 3 passed
```

The tests use a scripted fake Claude and the real MCP server in-process.

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `graph.py` `parse_route` | validate the router's JSON |
| 2 | `graph.py` `after_agent` | where the agent goes next |
| 3 | `graph.py` `tools` | run allowed tools, the sub-agent, and refuse the rest |
| 4 | `graph.py` `approve` | pause for a person with `interrupt()` |
| 5 | `graph.py` `do_hold` | act only on an approval, and record it |
| 6 | `guards.py` `ungrounded_ids` | ids the agent never saw |
| 7 | `guards.py` `redact_pii` | mask emails and phone numbers |
| 8 | `trajectory.py` `check` | judge the path, not only the answer |

`solutions/` mirrors `src/`.

## Run it

```bash
export ANTHROPIC_API_KEY=...
uv run shipgraph "How many of Caddo Ceramics' shipments are in exception?"
uv run shipgraph "Hold SH-0007147, the dock address is wrong"   # pauses, prints a thread id
uv run shipgraph --resume <thread-id> --as dana                 # later, even after a restart
uv run python -m shipgraph.evals                                # 8 trajectory tasks
```
