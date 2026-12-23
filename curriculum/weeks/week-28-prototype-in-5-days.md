# Week 28 — Prototype in 5 days

**Phase 5 · Week 28 of 30 · about 22 hours**

Your proposal was approved. Now you have five working days to put something real in front of the customer. On day 5, the head of claims and two handlers watch a demo. The goal is not a finished product. It is a working thin slice that makes the customer say exactly what is right and wrong, while changes are still cheap.

**Capstone deliverable this week** (from the curriculum): **a working demo shown to the “customer” on day 5, with their feedback written up.**

**Starter pack:** `week28-claimdesk.zip` (sent in our chat). Five TODOs; the starter shows **10 failed, 1 passed**. It builds the thin version from the Week 27 example: **auto glass claims, arriving by email, for one team**. If your own proposal chose a different first slice, keep the structure and change the domain pieces.

> **Role-play is required this week, not optional.** The day 5 demo is a role-play with me playing the insurer’s head of claims and two handlers, and the feedback you write up comes from it. On day 5, say **“Start Week 28 demo”**.

---

## Lesson 1 — What a five-day prototype is for

A prototype answers the riskiest questions, not the easiest ones. For the claims desk they are:

1. **Can we read what arrives?** Real FNOL emails are messy: dates without years, totals in attachments, quotes instead of invoices.
2. **Can we join it to their systems?** Policy data from the warehouse, claim history from the claims SaaS. In the prototype these are a CSV export and a JSON export, behind the same interface the real clients will use (`PolicyStore`, `ClaimsAPI`), so swapping them in Week 29 changes no other code.
3. **Do the routes match what handlers would do?** This is what the customer will argue about on day 5, and you want that argument.

What a prototype skips: authentication, scale, monitoring, a nice UI. It is honest about that in the demo. It never skips the human decision: even in a demo, the desk proposes and a named person decides.

### A five-day plan

| Day | Work |
| --- | --- |
| 1 | TODOs 1–2. Run the regex baseline on the sample inbox. Write 10 more FNOL emails in the style the customer described, including ugly ones. |
| 2 | Switch to Claude extraction (`--claude`) and compare with the baseline on all 14 emails, by hand, field by field. |
| 3 | TODOs 3–4. Check every route against what the handler in your discovery calls said they would do. |
| 4 | TODO 5 and the demo screen. Rehearse the script in `docs/demo-day.md` twice. |
| 5 | **Demo** (role-play below), then write up the feedback the same day. |

---

## Lesson 2 — Extraction you never trust

The model fills a fixed set of fields through a **forced tool call** (`tool_choice` names the tool, so the reply is always the same shape). That fixes the shape, not the content. `parse()` validates every field and collects all problems before raising once, so a handler keying in a failed extraction sees everything wrong at the same time:

- required fields present
- policy id in the insurer’s format (normalise the case first)
- loss date in ISO format and **not after the date the email arrived**: a model asked for a date without a year will sometimes invent the wrong one
- amount a real positive number: `"692"` as a string is a problem, and so is `True`, because in Python `bool` is a kind of `int`
- document type invoice or quote

A failed extraction is not an error page: the case goes to the queue as “needs keying” with the problems listed.

`RegexModel` is the baseline. It reads the four sample emails correctly and will fail on most of your ten new ones. That is the point: on day 2, you can show how much better Claude is than a regex, field by field, instead of asserting it.

### Exercise 2.1 — TODO 1 and TODO 2

Implement `cover_problems()` (unknown policy, cancelled, loss date outside the policy period, no glass cover) and `parse()`. Note one test case carefully: an **expired** policy still covers a loss that happened while it was active. “Expired” describes today, not the loss date.

---

## Lesson 3 — Checks and routes

`check()` does what a handler does by hand before deciding, and gives each finding a severity:

| Finding | Severity | Why |
| --- | --- | --- |
| not covered (from TODO 1) | block | nothing to pay |
| another glass claim on the same policy within 60 days | fraud | could be the same damage claimed twice |
| reported more than 30 days after the loss | review | late notice weakens the claim |
| amount over the glass limit | review | the payout is capped |
| VIN on the invoice is not the insured vehicle | review | wrong car, or a typo |
| a quote, not an invoice | review | the insurer pays on invoice |

`route()` then picks exactly one route, in priority order: **decline review** (a handler confirms the decline and sends the letter), **SIU** (the special investigations unit; the desk cannot decide), **handler** (anything to review, or over $1,000), **fast track** (one-click approval).

Look at sample `fnol-002`: a $1,950 Tesla windshield quote, two days after a paid glass claim on the same policy. Without the claims-history join it would be a routine handler case. This is the example to lead with on day 5.

### Exercise 3.1 — TODO 3 and TODO 4

Implement both, then go through your 14 emails and write down, for each, the route a handler from your discovery calls would choose. Every disagreement is a question for the demo.

---

## Lesson 4 — The human decision

`decide()` is the only way money moves, and it enforces the rules the customer’s compliance team will ask about:

- a named handler decides, never “system”
- SIU cases cannot be decided at the desk
- declining, or changing the proposed amount, requires a note
- every decision records who, when, the proposed amount and the approved amount

One more rule lives in `Desk.receive`: **never propose a payout on an uncovered claim.** The first version of this prototype proposed $440 on the expired policy, because the payout formula only looks at limits and the deductible. Running the demo inbox caught it. Run yours before every demo.

### Exercise 4.1 — TODO 5, then the screen

Implement `decide()`, run `claimdesk serve`, and work through all four sample claims on the screen as a handler would. Time how long each takes you.

---

## Role-play — demo day

Say **“Start Week 28 demo”** on day 5 and share your screen recording or paste what the screen shows as you go. I play the head of claims (who approved the budget), a senior handler with 20 years’ experience, and a new handler. Follow `docs/demo-day.md`. Expect real disagreement about routes: the senior handler thinks some fast-track claims need a look, and the head of claims wants to know what happens when the model is wrong. At the end, you get their feedback in their words: write it up in the table in `docs/demo-day.md`.

## Decomposition case — the feedback that changes the scope

After the demo, the head of claims emails: “Great work. Can it also handle windscreen claims that come in by phone? About 40% of glass claims are phoned in. And the handlers want it to order the replacement from our approved glass partner.”

Decide what goes into the Week 29 production build, what goes into the next proposal, and what you say no to. For each, give the reason in terms of the success metrics you agreed in Week 27. Then write the reply email. Say **“Review my Week 28 case”** and paste it.

## Writing task — the feedback write-up

Fill in the feedback table in `docs/demo-day.md` within an hour of the demo, in the customer’s words. Then write a one-paragraph summary for the head of claims: what you heard, what you will change in Week 29, what you will not, and the one decision you need from them. Send it (in the role-play) the same day.

---

## Done when

- [ ] TODOs 1–5 pass: **11 passed**, and `claimdesk demo` shows fast track, SIU and two decline reviews
- [ ] Ten more FNOL emails written, and Claude compared with the regex baseline field by field on all 14
- [ ] Every route checked against what a handler said they would do
- [ ] The day 5 demo is done, with feedback written up in the customer’s words the same day
- [ ] A Week 29 scope decided from the feedback, with a reply to the scope-change email

*What I checked:* the 11 tests pass with the solutions, the starter shows 10 failed and 1 passed, a fresh install with the solutions copied in passes, ruff is clean, and `claimdesk demo` gives the expected four routes. The tests use the regex baseline and FastAPI’s test client. `ClaudeModel` has not been called here: run it with your own API key on day 2 and check its output against `parse()`.
