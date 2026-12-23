# Week 17 — MCP I: the protocol and your first server

**Phase 3 · Week 17 of 30 · about 12–14 hours**

For four weeks you have written tools that only your own code could call: llmdesk's tool loop in Week 12, kb's retriever in Weeks 14–15. Every new client (a desktop app, an IDE, a teammate's agent) would need that glue written again. The Model Context Protocol (MCP) removes that glue. You write a server once, and any MCP client can find and use your tools, read your documents and offer your prompts.

FDEs build MCP servers all the time, because "let your AI use our system" is now one of the most common customer asks. This week you build **shipfast-mcp**: ShipFast's customers, shipments, tickets and policies as an MCP server, used by Claude Desktop, by the MCP Inspector and by your own Claude application. Next week it gets HTTP, real users and actions that change things.

**By the end of the week you can:**

- explain what goes over the wire in MCP, using messages you captured yourself
- choose between a tool, a resource and a prompt for a given capability
- design tools a model uses well: names, descriptions, schemas, errors and pagination
- test a server in-process with the real protocol, and run it over stdio for real clients
- be the host yourself: connect an MCP server to your own Claude tool loop

**Versions used.** MCP specification **2026-07-28** and the Python SDK **mcp 2.4.0**, as of December 2026. The 2026-07-28 revision changed a lot (no handshake, no sessions, no server-to-client requests). Most blog posts and tutorials you will find describe the older protocol. When something you read online disagrees with this week, check the date first.

**Starter pack:** `week17-shipfast-mcp.zip` (sent in our chat). Run `uv sync`, then `uv run pytest -q`. The starter shows **16 failed, 10 passed**. It depends on your llmdesk repo at tag v0.1.0.

---

## Lesson 1 — What MCP is, and what actually goes over the wire

MCP has three roles:

- **Host**: the application the user works in (Claude Desktop, an IDE, your own agent). It owns the model and decides what the model sees.
- **Client**: the part of the host that talks to one server. A host with three servers has three clients.
- **Server**: a program that offers capabilities: **tools** (actions the model can call), **resources** (data the application can read) and **prompts** (templates the user can pick).

Messages are JSON-RPC 2.0: requests with an `id`, results or errors that echo it. There are two standard transports. With **stdio**, the host starts your server as a subprocess and they exchange one JSON message per line on stdin and stdout. This is how desktop apps run local servers. With **Streamable HTTP**, the server is a web service: this is Week 18.

### What 2026-07-28 changed

Up to 2025 a connection began with an `initialize` handshake, and HTTP servers kept a session. The 2026-07-28 revision removed both:

- **Every request carries its own context** in `_meta`: the protocol version, client info and client capabilities. Any server instance can answer any request, so an HTTP server can sit behind a plain load balancer.
- **`server/discover`** replaces the handshake. A client calls it when it wants the server's capabilities and instructions. Servers must implement it.
- **Servers cannot send requests to clients.** Server-initiated sampling, elicitation and roots are gone. When a tool needs input from the user mid-call, it returns an "input required" result and the client retries with the answers (multi round-trip requests). That is Week 18.
- Every result says what kind it is (`resultType`), and list results tell clients how long they may cache them (`ttlMs`, `cacheScope`).

### See it yourself

The starter includes `tools/spy.py`, a 30-line program that sits between a client and a stdio server and logs every line. Here is the start of a real capture (the `_meta` contents are shortened):

```
-> {"jsonrpc":"2.0","id":1,"method":"server/discover",
    "params":{"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28",
                       "io.modelcontextprotocol/clientInfo":{...},
                       "io.modelcontextprotocol/clientCapabilities":{}}}}
<- {"jsonrpc":"2.0","id":1,"result":{"capabilities":{"tools":{...},"resources":{...},"prompts":{...}},
    "instructions":"ShipFast is a Texas logistics company. ...",
    "supportedVersions":["2026-07-28"],"resultType":"complete","cacheScope":"private","ttlMs":0, ...}}
-> {"jsonrpc":"2.0","id":2,"method":"tools/call",
    "params":{"name":"get_shipment","arguments":{"shipment_id":"SH-0007147"},"_meta":{...}}}
<- {"jsonrpc":"2.0","id":2,"result":{"content":[{"type":"text","text":"{\"shipment_id\":...}"}],
    "structuredContent":{"shipment_id":"SH-0007147","status":"in_transit", ...},
    "isError":false,"resultType":"complete"}}
```

I checked this capture by running the SDK client through `spy.py` against the solution. Three things to notice. Every request repeats the `_meta` block, because nothing is remembered between requests. The tool result carries the same data twice, as `structuredContent` for programs and as text for older clients. And `instructions` comes from the server: it is how a server tells every client's model how to use it.

One surprise in my capture: after the first `tools/call`, the SDK client sent `tools/list` before its next call. It fetches the tool listing so it can check results against each tool's output schema. Clients do work you did not ask for, which is one more reason to watch the wire when something behaves oddly.

### Exercise 1.1 — Capture your own

Run `spy.py` with the starter (before you write any TODO) and call `tickets_for` from a short script with `Client`. Then answer:

1. What is the first method on the wire, and how does the server learn the client's protocol version on the *second* request?
2. Why could a 2025-era HTTP server not sit behind a round-robin load balancer, and why can a 2026-07-28 server?

- Hint

  Look at what each request carries. Then ask: what did a 2025 server have to remember between requests, and where was it kept?
- Solution
  1. `server/discover`. The second request carries the version again in its own `_meta`; the server does not remember it.
  2. A 2025 server created a session at `initialize` and expected later requests (with the `Mcp-Session-Id` header) to reach the instance holding it, so you needed sticky sessions or shared session storage. A 2026-07-28 request carries everything it needs, so any instance can answer it.

---

## Lesson 2 — Tools: the part the model sees

A tool's name, description and input schema go into the model's context on every turn. That text *is* the interface, and it decides whether the model uses the tool well. In the SDK you write an ordinary function:

```python
@server.tool(annotations=READ_ONLY)
def get_shipment(shipment_id: str) -> Shipment:
    """Look up one shipment by its id (SH- followed by 7 digits): status, carrier,
    origin, destination, promised and delivered dates."""
```

The SDK turns the docstring into the description, the type hints into the input schema, and the Pydantic return type into an output schema plus `structuredContent`. A `Literal[...]` becomes an `enum` the model can see. A default value makes a parameter optional. A function that returns a list gets wrapped: the structured content is `{"result": [...]}`.

### Rules for tools a model uses well

1. **One task per tool, named as a verb.** `get_shipment`, `list_shipments`, `find_customers`. Not `shipfast_api(action, params)`: a model cannot see what a generic tool does.
2. **Say the formats.** "SH- followed by 7 digits" saves a failed call every time the model has only "7147".
3. **Point to the next step.** `list_shipments` says how to get the next page. The "no customer" error says to use `find_customers`.
4. **Cap what comes back.** Every list tool has a `limit` with a ceiling, and a cursor for more. Thousands of rows in one result waste context and money, and can push out everything else.
5. **Annotate honestly.** `readOnlyHint`, `destructiveHint`, `idempotentHint` and `openWorldHint` tell clients what a tool does, so they can decide what to confirm with the user. They are hints: clients must not trust them from servers they do not trust.

### Two kinds of failure

This distinction matters more than any other this week:

- **A tool error** is a result with `isError: true`. The model reads it and can correct itself: fix the id format, call `find_customers` first. Raise `ToolError("...")` for anything the model could fix or should know about.
- **A protocol error** is a JSON-RPC `error`. It means the request itself was wrong, and it usually goes to the host, not the model.

I checked how the SDK (2.4.0) handles each case against the solution:

| What happened | What came back |
| --- | --- |
| `ToolError("no shipment SH-9999999")` | result, `isError: true`, text "Error executing tool get\_shipment: no shipment SH-9999999" |
| `{"shipment_id": 7147}` (a number) | result, `isError: true`, Pydantic's "Input should be a valid string" |
| `{}` (argument missing) | result, `isError: true`, "Field required" |
| an extra argument `verbose: true` | ignored; the call succeeded |
| `status: "lost"` (not in the enum) | result, `isError: true`, lists the allowed values |
| a tool name that does not exist | result, `isError: true`, "Unknown tool: delete\_everything" |

Schema checks happen before your function runs, and they come back as tool errors, so the model gets a chance to retry. Your code only needs to check what the schema cannot express, like the `SH-` format.

### Pagination with cursors

`list_shipments` returns `{items, next_cursor}`. The cursor is **opaque**: a base64 string the client must pass back unchanged. Why not `page=3`? Because an opaque cursor lets you change how paging works later (switch to keyset paging on `created_at`, add a snapshot id) without changing the tool's interface. The same reason MCP's own list methods use cursors.

### Exercise 2.1 — TODO 1 and TODO 2

Implement `get_shipment` (normalise with `strip().upper()`, check the format, look it up, raise `ToolError` with a useful message) and `list_shipments` (filter by status, sort newest first with ties broken by id, slice from the cursor, return the next cursor or `None`). Tests: `test_get_shipment_*`, `test_list_shipments_*`.

- Hint

  For TODO 2, the cursor only has to hold the offset of the next item; `encode_cursor` and `decode_cursor` are written for you. Return `None` when `start + len(page)` reaches the end, or the client loops forever on an empty page.
- Solution

  See `solutions/src/shipfast_mcp/server.py`. The key lines for TODO 2:

  ```python
  rows.sort(key=lambda s: (s.created_at, s.shipment_id), reverse=True)
  start = decode_cursor(cursor) if cursor else 0
  page = rows[start:start + limit]
  end = start + len(page)
  return ShipmentPage(items=page, next_cursor=encode_cursor(end) if end < len(rows) else None)
  ```

  The tie-break matters: without it, two shipments created in the same minute could swap places between pages, and one would appear twice while the other never appears.

### Exercise 2.2 — TODO 3, and a description you rewrite

Implement `find_customers`: a case-insensitive match on name, or a key prefix; key matches first; `limit` capped to 1–25; an empty query is a tool error. Then rewrite the docstring of `tickets_for` so that a model which only knows a customer's *name* would know what to call first. Show your new docstring in your notes.

- Solution

  One good version: "Support tickets for a customer (by customer key, CRM-xxxxx; use find\_customers if you only have a name) or about one shipment (SH-xxxxxxx). Give exactly one of the two. Newest first." It names both formats, the fallback tool, the rule, and the order.

---

## Lesson 3 — Resources and prompts: who decides

The three kinds of capability differ by **who chooses to use them**:

|  | Chosen by | Shipfast-mcp has | Use it for |
| --- | --- | --- | --- |
| Tool | the model | 5 read-only tools | actions and queries the model decides to make |
| Resource | the application (often the user, by attaching it) | `kb://policies` and `kb://policies/{doc_id}` | documents and data to put in context |
| Prompt | the user (a slash command or menu) | `draft_reply`, `customer_brief` | repeatable tasks with the facts gathered for them |

A resource has a URI. A **resource template** like `kb://policies/{doc_id}` covers many resources: the SDK passes `doc_id` to your function. The index `kb://policies` is a fixed resource that lists them. `search_policies` is a tool that returns resource URIs, so the model can find a policy, and the application can then attach the whole document.

In 2026-07-28, "resource not found" is a JSON-RPC error with code **-32602** (invalid params). I checked: reading `kb://policies/nope` from the solution raised `MCPError` with code -32602 and the URI in `data`.

### The existence leak

ShipFast's knowledge base has 16 documents. Six are hidden from customers: five internal and one superseded. Your resource must answer "no policy X" for those six *exactly* as it does for an id that never existed. If hidden documents gave a different error ("access denied"), anyone could list ShipFast's internal document ids by trying names. You saw the same idea as a leak test in Week 15.

### Prompts that carry facts

A good prompt does the dull part for the user: `draft_reply(ticket_id)` looks up the ticket, the customer and the shipment, and puts the facts in the message with the rules (cite policies, never promise a date, under 150 words). The user picks one ticket; the model starts with everything it needs.

Errors in prompts are protocol errors, so pick the code. I checked: raising `ValueError` inside a prompt reached the client as `-32603 Internal server error`, with the message hidden. Raising `MCPError(code=INVALID_PARAMS, message="no ticket ...")` reached it as -32602 with the message. The first tells the user your server is broken; the second tells them the ticket id is wrong.

### Exercise 3.1 — TODO 4 and TODO 5

Implement the `policy` resource (public and current only, one `ResourceNotFoundError` message for everything else) and the `draft_reply` prompt. Tests: `test_resources_prompts.py`.

- Hint

  For TODO 4, a policy is current when `superseded_by is None`. For TODO 5, not every ticket mentions a shipment, and a ticket can mention a shipment id that is not in this export. The test for tickets without one checks that you do not print a "Shipment SH-" line.

### Exercise 3.2 — Classify

For each capability, say tool, resource or prompt, and why: (a) the full text of ShipFast's damage claims policy; (b) "cancel shipment"; (c) "weekly account review for customer X"; (d) today's list of shipments in exception; (e) a customer's contract PDF.

- Solution

  (a) Resource: a document the user or app attaches. (b) Tool, and a destructive one (Week 18 adds confirmation). (c) Prompt: a user-chosen, repeatable task. (d) Either: a resource if users attach it as context, a tool if the model should decide to check it. When unsure, make it a tool, because today most clients support tools best. (e) Resource, with access control (Week 18).

---

## Lesson 4 — Testing, running and connecting

### Test in-process with the real protocol

```python
async with Client(build_server(store)) as mcp:
    result = await mcp.call_tool("get_shipment", {"shipment_id": "SH-0007147"})
```

`Client(server)` connects to the server object in memory, but the requests still go through the full protocol: schema validation, error mapping, structured content. The tests use pytest's `anyio` plugin (`pytestmark = pytest.mark.anyio`). One test, `test_the_server_runs_over_stdio`, starts the server as a real subprocess, the way desktop clients do.

One rule for stdio servers: **never print to stdout.** Stdout carries the protocol, and a stray `print()` corrupts it. Log to stderr. The MCP specification also says stdio servers should not use the OAuth flow: they get credentials from the environment their host gives them.

### Run it in real clients

- **MCP Inspector**: `npx @modelcontextprotocol/inspector uv run shipfast-mcp`. Inspector 2 needs Node 22 or newer, and it starts in the legacy protocol era by default. Set **Protocol Era** to `auto` or `modern` in its server settings to see 2026-07-28 traffic.
- **Claude Desktop**: copy `claude_desktop_config.example.json` into Claude Desktop's config, with your clone's absolute path, and restart it. Your five tools appear in the tools menu.

The Inspector's Protocol Era setting and Node requirement come from the Inspector documentation; I could not run the Inspector or Claude Desktop in my workspace, so check those two steps yourself.

### Be the host: `bridge.py`

In your own application, you are the host. `bridge.py` connects your Week 12 tool loop to any MCP server:

1. `list_tools()` and turn each tool into a Claude tool definition: `name`, `description`, `input_schema` (TODO 6).
2. Send them to Claude with the server's `instructions` in the system prompt.
3. For each `tool_use` block, `call_tool()` through MCP and turn the result into a `tool_result`: structured content as JSON when there is some, text otherwise, and `is_error` passed through (TODO 7).

The Messages API can also connect to MCP servers itself, with its **MCP connector** (`mcp_servers` plus an `mcp_toolset` in `tools`, behind an `mcp-client-...` beta header). It only supports tools, and the server must be reachable at a public `https://` URL, so it cannot reach a stdio server on your laptop. You use it in Week 18, once your server speaks HTTP.

### Exercise 4.1 — TODO 6 and TODO 7, then ask a real question

Implement both, run `test_bridge.py`, then (with your API key) run `uv run shipfast-ask "Which of CRM-00579's shipments are in exception, and are there open tickets about them?"`. Record which tools it called and what it cost (the Ledger prints it in `llmdesk` logs).

### Exercise 4.2 — What the tools cost

The five tool definitions add up to about 1,900 characters of JSON in my run of the solution, sent on every turn of the loop. Use the token counting endpoint (`client.messages.count_tokens` with and without `tools=`) to measure what they cost in tokens, and work out what 1,000 questions of four turns each cost on Sonnet 5.5 ($2 per million input tokens) for the tool definitions alone. Then name one way to cut it.

- Solution

  The token count is yours to measure. The method: (tokens with tools − tokens without) × 4 turns × 1,000 questions × $2 / 1,000,000. Ways to cut it: prompt caching of the tools prefix (Week 12: tools come first in the cache order), fewer and broader-purpose tools, shorter descriptions that keep the formats, or deferring rarely used tools.

---

## Build — shipfast-mcp, in stages

| Stage | You do | Done when |
| --- | --- | --- |
| 1 | Unzip, `uv sync`, run the tests. Read `store.py` and the data README. | 16 failed, 10 passed |
| 2 | Capture the wire with `spy.py` (Exercise 1.1) | you can name every method in your log |
| 3 | TODO 1–3: tools | `test_tools.py` passes |
| 4 | TODO 4–5: resource and prompt | `test_resources_prompts.py` passes |
| 5 | Open the server in the MCP Inspector; call every tool, read a policy, run `draft_reply` | screenshot of the Inspector in your repo’s `docs/` |
| 6 | TODO 6–7: the bridge; run `shipfast-ask` on three real questions | `test_bridge.py` passes; answers and costs in `docs/week17.md` |
| 7 | Register the server in Claude Desktop (or Claude Code) and ask the same three questions there | notes on how the answers differed |
| 8 | Push to GitHub as `shipfast-mcp`, tag `v0.1.0` | 26 passed, ruff clean, CI green |

Week 18 depends on tag `v0.1.0`, the same way this week depends on llmdesk’s.

---

## Role-play — “Can your AI just use our system?”

Message me **“Start Week 17 role-play”**. I play Teresa Okafor, Director of Customer Operations at ShipFast. Her team uses Claude Desktop, and she has heard that MCP can connect it to “everything”. She wants it connected to ShipFast’s production database by Friday, with write access, “so the AI can fix bad addresses itself”.

Your goals:

- find out what her team actually needs to do (which questions, which actions, how often)
- explain, without jargon, the difference between reading data and changing it, and why you would ship read-only first
- agree a first scope that you could demo on Friday: which tools, which data, who can use it
- bring up at least one risk she has not thought of (who sees which customers, what the model could do with a bad prompt, where the logs go)

Afterwards I give you feedback on scope control and on how clearly you explained risk.

---

## Decomposition case — Lone Star Freight’s ten-tool server

ShipFast’s partner Lone Star Freight has written their own MCP server so ShipFast’s agents can book loads with them. It exposes one tool, `lsf_api(endpoint: str, method: str, body: dict)`, described as “Call the Lone Star Freight API”, and nine resources, one per API endpoint, each holding the endpoint’s documentation. ShipFast’s agent calls it wrongly about a third of the time, and once booked a load for the wrong date.

Write a one-page review:

1. Why does the model struggle with this design? Name at least three causes, tied to this week’s rules.
2. Propose a replacement tool list (names, one-line descriptions, key parameters, annotations).
3. Which of those tools must be treated as destructive, and what should a client do before calling them?
4. What would you ask Lone Star Freight before agreeing to depend on their server?

Message me **“Review my Week 17 case”** with your answer.

---

## Writing task — a server README for someone who is not you

Write the `README.md` that ships with shipfast-mcp, for a ShipFast operations analyst who uses Claude Desktop and has never seen a terminal. Include: what the server lets Claude do and not do; how to install it, step by step; three example questions; what data it can see; and who to contact when it is wrong. At most one page. Then a separate section for developers: how to run the tests and the Inspector.

---

## Done when

- [ ] All 26 tests pass, ruff is clean, CI is green, tag `v0.1.0` is pushed
- [ ] Your wire capture is in `docs/`, with every method labelled
- [ ] You have used the server from three clients: the Inspector, Claude Desktop (or Claude Code), and `shipfast-ask`
- [ ] `docs/week17.md` has your three questions, the tools each client called, and the cost from `shipfast-ask`
- [ ] Exercise 4.2: you measured what the tool definitions cost in tokens, and know one way to cut it
- [ ] You can explain, in two minutes and without notes, the difference between a tool error and a protocol error, and why it matters to the model
- [ ] Role-play done, case reviewed, README written

**Next week:** the same server over Streamable HTTP, with OAuth bearer tokens, per-user access to customers, a destructive action that asks the user to confirm, audit logs, and a deployment that Claude’s MCP connector can reach.
