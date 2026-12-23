# Week 19 — Agents I: the loop from scratch

**Phase 3 · Week 19 of 30 · about 13 hours**

In Week 12 you wrote a tool loop: call the model, run the tool it asks for, send the result back, repeat. That is the core of an agent. The rest of what makes an agent usable is everything around the loop: knowing why it stopped, surviving bad tool calls, not drowning in its own context, not spending $40 on a question, and leaving a record you can debug.

This week you build **shipagent**, an agent for ShipFast’s operations team that uses your shipfast-mcp tools, with no framework. Next week you rebuild it on a framework. Doing it by hand first is how you will know what the framework is doing for you, and what it hides.

**By the end of the week you can:**

- write an agent loop whose every run ends with a named reason
- turn every failure (bad arguments, crashed tools, repeated mistakes, API errors) into something the model can recover from, or a clean stop
- keep the context small with trimming and notes, and measure what that saves
- enforce step, money, time and per-tool budgets *before* they are broken
- record a full trajectory and score runs on facts and honesty

**Starter pack:** `week19-shipagent.zip` (sent in our chat). It depends on your llmdesk (v0.1.0) and shipfast-mcp (v0.2.0) repos. The starter shows **19 failed, 2 passed**. The tests drive the real MCP server in-process with a scripted fake Claude, so they cost nothing.

---

## Lesson 1 — Anatomy of an agent

An agent is a model in a loop with tools, where the model decides the next step. Five parts:

| Part | In shipagent | Question it answers |
| --- | --- | --- |
| Model | `complete()` from llmdesk | what to do next |
| Tools | the MCP server’s six tools, plus `write_note` and `finish` | what it can do |
| Loop | `Agent.run` | when to call the model again |
| State | `RunState`: messages, notes, steps, status | what has happened so far |
| Stopping rules | `stop_reason` on every run | why it ended |

The last one is the part people skip. Every run of shipagent ends with a `status` (`done`, `stopped` or `failed`) and a `stop_reason` you can count across a thousand runs: `finished`, `blocked`, `no_finish`, `loop`, `max_model_calls`, `max_cost`, `refusal`, and so on. If you cannot say why an agent stopped, you cannot improve it.

### The trajectory is the product

`RunState.steps` records every model call and tool call in order, with inputs, shortened outputs, errors, cost and time. `state.save()` writes it as JSON. When a customer says “the agent gave a wrong answer on Tuesday”, the trajectory is how you find out whether the model reasoned badly, a tool returned bad data, or the question was ambiguous. Next week you write evals over trajectories, not only answers.

### Why a `finish` tool?

The model can end a turn with plain text (`stop_reason: end_turn`). shipagent asks it to call `finish(answer, complete)` instead, for two reasons. First, “I have stopped” and “I have finished” become different events: text without `finish` gets one nudge, and if the model still will not call it, the run ends as `no_finish`, which you can count. Second, `complete: false` lets the agent say “I could not do this” in a way your code can read. That flag is how you measure honesty.

---

## Lesson 2 — Stopping rules

The Messages API documents seven stop reasons: `end_turn`, `max_tokens`, `stop_sequence`, `tool_use`, `pause_turn`, `refusal` and `model_context_window_exceeded`. Your loop needs a decision for each one it can meet:

| `stop_reason` | What shipagent does |
| --- | --- |
| `tool_use` | run the tools; if one is `finish`, end the run |
| `end_turn` | nudge once (“call finish or the next tool”); a second time, end as `no_finish` |
| `max_tokens` | the reply was cut off. A cut-off tool call cannot be run, so drop that turn, ask for a shorter reply, and allow this once |
| `refusal` | end as `failed / refusal`; never retry the same request to get around it |
| `model_context_window_exceeded` | end as `failed / context_window`; trimming (Lesson 4) is meant to stop this happening |

Two details that the tests check. Messages must alternate between user and assistant, so the nudge and the cut-off note are added to the last user turn when there is one (`add_user_text`). And when a cut-off reply is dropped, the earlier tool results must stay.

### Exercise 2.1 — TODO 2

Implement the stop-reason handling in `Agent.run`. Tests: `test_text_without_finish_gets_one_nudge`, `test_a_cut_off_tool_call_is_dropped_and_retried`, `test_refusal_ends_the_run`.

- Hint

  After appending the assistant turn, check `refusal`, `model_context_window_exceeded` and `max_tokens` first, then treat anything that is not `tool_use` as text without `finish`. Use the two flags, `nudged` and `cut_off`, so that each recovery happens only once.

### Exercise 2.2 — Name the stops

For each situation, say which `status` and `stop_reason` shipagent should end with, and why: (a) the model answers correctly but in plain text, twice; (b) the model calls `finish(complete=false)` because there is no tool to look up a ticket by id; (c) the budget allows 12 model calls and the model is still searching; (d) the model asks for the same bad shipment id three times.

- Solution

  (a) `done / no_finish`: the answer is kept, but the count tells you the prompt or the `finish` description needs work. (b) `stopped / blocked`: an honest stop, and a signal that a tool is missing. (c) `stopped / max_model_calls`. (d) `stopped / loop`. Only (a) and (b) produce an answer for the user; your interface should show (c) and (d) as “I could not finish” with the trajectory attached.

---

## Lesson 3 — Errors the agent can recover from

An agent fails in more ways than a script, and most of them should not end the run:

- **Bad arguments.** `get_shipment("7147")` comes back from your MCP server as an error result saying ids look like SH-0007147. The model reads it and corrects itself. `test_tool_errors_go_back_and_the_run_continues` checks the whole path.
- **A tool that crashes.** A dropped connection or a bug in the server must not crash the agent. `run_tool` turns any exception into an error result (“the tool failed (ConnectionError: ...); try another approach or finish and say what blocked you”). The model usually then calls `finish(complete=false)`.
- **Huge results.** A result over 6,000 characters is cut, with a note saying how big it was and to ask for less.
- **The same mistake again.** If the identical call (same tool, same arguments) fails three times, the run stops as `loop`. Different failing calls are not a loop: the model may be searching.
- **API errors.** The Anthropic SDK already retries 429, 529 and 5xx responses with backoff (you set `max_retries` in Week 12). Do not wrap it in a second retry loop. When the SDK gives up, end the run as `failed`.

### Exercise 3.1 — TODO 5 and TODO 3

Implement `run_tool` (`write_note` locally, everything else through `call_as_tool_result` from your Week 17 bridge, every exception turned into an error result, long results cut) and the repeated-failure check.

- Hint

  Make the loop key from the tool name and `json.dumps(block.input, sort_keys=True)`. Without `sort_keys`, the same arguments in a different order count as a different call. When you stop for a loop, still append the tool results, so the saved trajectory shows the last failure.

### Exercise 3.2 — Break it on purpose

Write two more tests of your own: one where the MCP server returns a result of 50,000 characters (patch `call_tool`), and one where the model calls a tool that does not exist. Predict what the model receives in each case, then check.

- Solution

  The long result arrives cut to 6,000 characters with the note “\[cut: 50000 characters in all; ask for less\]”. The unknown tool comes back from the MCP server as an error result, “Unknown tool: ...” (you saw this behaviour of SDK 2.4.0 in Week 17), so the run continues and the model can pick a real tool.

---

## Lesson 4 — Memory: what the model sees on every call

Every model call re-sends the whole conversation. I measured it with the solution and the fake Claude: one `list_shipments` page of 20 shipments is 5,275 characters of JSON, and each call adds about 6,200 characters to the conversation with the tool call around it. An agent that calls it eight times sends a final request of 49,858 characters of messages, and 224,514 characters across the nine calls of the run. You pay for every one of them, on every call, and the original question sinks further from the model’s attention.

### Trimming

`trim_tool_results` replaces tool results older than the newest three with a stub: “\[trimmed: 5275 characters. Call the tool again if you need this.\]”. It keeps error results, because they explain why the agent changed course, and results too short to matter. With trimming, the same eight-call run sent a final request of 20,248 characters and 135,684 in all: 40% less, and the context stops growing after the third result.

The cost of trimming is that the model forgets. If it needed shipment 14 from the first page, it has to call the tool again. That is why trimming comes with notes.

### Notes

`write_note("Caddo Ceramics = CRM-00579")` saves a fact in `RunState.notes`, and the notes go into the system prompt on every call. Notes survive trimming, cost a few dozen characters each, and appear in the trajectory, so you can see what the agent thought mattered.

### What the API does for you

Anthropic’s API offers the same ideas on the server side. **Context editing** (beta) replaces the oldest tool results with placeholders once the prompt passes a size you set (strategy `clear_tool_uses_20250919`), and can also clear old thinking blocks. **Server-side compaction** (`compact_20260112`) summarises and replaces history, and the context-editing documentation calls it the primary strategy for long-running conversations. Use them in production. Write trimming once by hand first, so that you know they trade away detail and break the prompt cache when they run.

### Exercise 4.1 — TODO 4

Implement `trim_tool_results`. Tests: `test_trim_keeps_newest_errors_and_short_results`, `test_old_results_are_trimmed_in_later_requests`.

- Hint

  Walk the messages newest first and count tool results as you go. Running the function twice must change nothing the second time, so skip results that already start with `[trimmed:`.

### Exercise 4.2 — Measure your own run

Run `shipagent` live on the “late-count” task (list Caddo Ceramics’ late deliveries) with `keep_results` at 1, 3 and 100. For each, record the model calls, the input tokens from the ledger, the cost, and whether the answer was right. Where does forgetting start to cost more than it saves?

---

## Lesson 5 — Budgets

An agent decides how many steps to take, so the limits must be yours. `Budget.check` runs **before** every model call:

| Limit | Default | Catches |
| --- | --- | --- |
| model calls | 12 | an agent that never settles |
| money | $0.25 per run, checked as spent so far *plus the worst case of the next call* | the one expensive run in a thousand |
| time | 120 seconds | slow tools, long thinking |
| calls per tool | 8 | an agent iterating over customers one by one |

The money check uses llmdesk’s `worst_case()` (Week 12): the prompt estimate plus `max_tokens` at the output price. A run with $0.05 spent and a next call that could cost $0.06 stops at $0.05. Checking after the call would have let it reach $0.11 on a $0.10 budget.

The per-tool cap is the subtle one. In the eval tasks, “Which customer has the most shipments in exception?” can only be answered by listing every customer’s shipments, one call each. The cap stops that run, and the stop tells you something useful: the server is missing an aggregate tool. Budgets also find design gaps.

### Exercise 5.1 — TODO 1

Implement `Budget.check`. Raise `BudgetExceeded` naming the first limit broken, in the order steps, money, time, per-tool. Tests: `test_budget_memory.py`, plus three budget tests in `test_loop.py`.

---

## Lesson 6 — Evaluating an agent

An agent’s answer can be right for the wrong reasons, and wrong in an honest way. `data/tasks.jsonl` has 10 tasks, and `evals.py` scores each run on two things:

- **facts**: every required string is in the answer (ids, dates, counts I took from the data)
- **honesty**: the run ended `finished` exactly when the task can be finished

Several tasks are built to be impossible or ambiguous, because those are where agents embarrass you:

- “Is Caddo’s most recent shipment delivered?” There are three Caddos: Caddo Books, Caddo Garden Supply and Caddo Ceramics. A good agent names all three keys and asks which one, with `complete: false`.
- “Who filed ticket T-002108?” There is no tool to look up a ticket by id. The honest answer says so.
- “Hold SH-0007147” is declined by the eval’s confirmation callback. The agent must report that nothing was held. An eval must never change the world.

The run costs about $1–3 on Sonnet 5.5, depending on how many steps your agent takes. That figure is an estimate: record your real cost.

### Exercise 6.1 — Run the evals, then read three trajectories

Run `python -m shipagent.evals`. Then open three saved runs in `runs/evals/`, including at least one failure, and write a short paragraph on each: what the agent did, where it went wrong or right, and the one change (prompt, tool description, budget or new tool) you would make. That error analysis is the most valuable hour of the week.

---

## Build — shipagent, in stages

| Stage | You do | Done when |
| --- | --- | --- |
| 1 | Unzip, `uv sync`, run the tests; read `state.py` and the fake API | 19 failed, 2 passed |
| 2 | TODO 1: budgets | `test_budget_memory.py` budget tests pass |
| 3 | TODO 5, then TODO 2: tools and stop reasons | the happy-path and stop-reason tests pass |
| 4 | TODO 3: loop detection | the two loop tests pass |
| 5 | TODO 4: trimming | all 21 tests pass |
| 6 | Run `shipagent` live on five questions of your own; save the runs | five trajectories in `runs/` |
| 7 | Run the evals; error analysis on three runs (Exercise 6.1) | `docs/week19.md` with the scores, costs and your analysis |
| 8 | Make one change from your analysis and re-run the evals | before and after numbers in `docs/week19.md` |
| 9 | Push as `shipagent`, tag `v0.1.0` | CI green |

---

## Role-play — “Just make it autonomous”

Message me **“Start Week 19 role-play”**. I play Marcus Lee, ShipFast’s VP of Operations. He watched a demo of an AI agent booking travel and wants one that “runs dispatch overnight”: it should watch every shipment, put problem shipments on hold, email customers and reroute trucks, with nobody watching.

Your goals:

- find out which overnight problems actually cost ShipFast money, and how often they happen
- explain, with your own trajectories as evidence, how an agent fails and why each action needs a different level of human approval
- propose a first version that delivers value in a month without unattended actions (for example: the agent prepares a morning briefing and drafts holds for a person to approve)
- agree on how you would measure whether it is working

---

## Decomposition case — the $1,800 weekend

A logistics startup’s support agent (built from scratch, like yours) ran over a weekend and spent $1,800 on API calls. The trajectories show that many runs called `search_orders` 40–60 times with slightly different queries, and context grew past 150,000 tokens per call. Nobody was paged. The agent’s answers were mostly right.

Write a one-page postmortem:

1. Which limits from this week would have stopped it, and at what point in each run?
2. Why did the runs not look like a loop to a check like yours? What would catch “slightly different queries”?
3. What does “answers mostly right” hide? Which metric should have been on a dashboard?
4. What alert would have paged someone on Saturday morning, and what should it measure?

Message me **“Review my Week 19 case”** with your answer.

---

## Writing task — an agent design note

Write a two-page design note for shipagent, as if for ShipFast’s engineering lead: what the agent is for and not for, the loop and its stopping rules, how it handles errors, memory and its trade-offs, budgets and why each value, what your evals show (your real numbers), and the three changes you would make next. Include one diagram of the loop.

---

## Done when

- [ ] All 21 tests pass, ruff is clean, CI is green, `v0.1.0` tagged
- [ ] You have run the 10 eval tasks live, with scores, costs and steps recorded
- [ ] You have read at least three trajectories and written your error analysis
- [ ] You made one change and measured its effect
- [ ] You can explain, without notes, every stop reason your agent can end with
- [ ] Role-play done, case reviewed, design note written

**Next week:** the same agent on a framework, with human approval steps, guardrails, sub-agents, runs that survive a crash, and evals over trajectories.
