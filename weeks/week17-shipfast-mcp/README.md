# Week 17: shipfast-mcp

ShipFast's customers, shipments, tickets and policies, served over the Model Context
Protocol, so that any MCP client (Claude Desktop, Claude Code, an IDE, your own agent)
can use them without custom glue code.

## Setup

```bash
uv sync                      # needs your llmdesk repo tagged v0.1.0 (Week 12)
uv run pytest -q             # starter: 16 failed, 10 passed
```

If your llmdesk lives elsewhere, change `[tool.uv.sources]` in `pyproject.toml`.

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `server.py` `get_shipment` | normalise, validate, look up; errors the model can act on |
| 2 | `server.py` `list_shipments` | filter, sort, cursor pagination |
| 3 | `server.py` `find_customers` | name/key search with a capped limit |
| 4 | `server.py` `policy` resource | only current public policies; one "not found" for everything else |
| 5 | `server.py` `draft_reply` prompt | assemble the facts for a ticket reply |
| 6 | `bridge.py` `anthropic_tools` | MCP tool listings to Claude tool definitions |
| 7 | `bridge.py` `call_as_tool_result` | MCP results to `tool_result` blocks |

Stuck? `solutions/` mirrors `src/`. Try first; compare after.

## Run it

```bash
uv run shipfast-mcp                         # stdio server (waits for a client on stdin)
npx @modelcontextprotocol/inspector uv run shipfast-mcp   # browse it in the Inspector
uv run shipfast-ask "Which of CRM-00579's shipments are in exception?"   # needs ANTHROPIC_API_KEY
python tools/spy.py wire.log -- uv run shipfast-mcp        # log every JSON-RPC message
```

`claude_desktop_config.example.json` shows how to register the server with Claude Desktop
(replace the path with your clone's absolute path).

## Data

`data/shipfast.json` is a 26-customer export from your Week 11 warehouse (276 shipments,
47 tickets). `data/policies/` is the Week 14 knowledge base: 16 documents, 10 of them
current and customer-facing. The server hides the other 6.
