# Week 27 — Discovery and scoping

**Phase 5 · Week 27 of 30 · about 18 hours**

Phase 5 is the capstone, and it starts the way real FDE work starts: not with code, but with a customer who has a vague problem and a budget. The capstone customer is a **regional insurer that wants a claims desk**: something that helps their claims handlers deal with first notice of loss, documents and photos, and routine decisions faster. This week you find out what they actually need, agree how success will be measured, and propose a first version small enough to ship in six weeks.

**Capstone deliverables this week** (from the curriculum’s capstone brief):

- three recorded discovery calls (I play the customer)
- a problem statement
- success metrics the customer signs
- a one-page proposal with a thin first version

**Starter pack:** `week27-scopekit.zip` (sent in our chat). Five TODOs; the starter shows **13 failed**. It includes a complete worked example for ShipFast and empty templates for the claims desk.

> **Role-play is required this week, not optional.** The capstone cannot be completed without it: your three discovery calls are role-plays with me playing the insurer. When you reach this week, start each one by saying **“Start capstone discovery call 1”** (then 2 and 3), then **“Start Week 27 role-play”** once your proposal passes `scopekit check`. Record yourself.

---

## Lesson 1 — Running a discovery call

A discovery call answers four questions: **what hurts, how much, for whom, and what would have to be true** for a solution to be used. Most new FDEs fail it the same way: they pitch. Talk for less than a third of the call.

A structure for 45 minutes:

1. **Their day (15 min).** “Walk me through the last claim you handled, from the first call.” Ask for the last real one, not the typical one; people describe the typical case as they wish it were.
2. **The numbers (10 min).** How many, how long, how often it goes wrong, what it costs. If they don’t know, ask who would, and write an ASK.
3. **The constraints (10 min).** Systems, data, rules, regulators, who must approve. In insurance this is where the real scope is set: claims decisions are regulated, and a handler stays accountable for each one.
4. **Close (5 min).** Read back what you heard, name one thing you agreed, and leave with the next question and the next person to talk to.

Record the call (with permission), then **tag your notes while listening back**. scopekit reads six tags:

| Tag | Meaning | Example |
| --- | --- | --- |
| FACT | something true they told you, with who said it | `FACT: 40% of claims arrive by email (who: Priya)` |
| QUOTE | their words, worth putting in the proposal | `QUOTE: "Every claim gets typed in twice." (who: Priya)` |
| ASSUME | something you believe but have not confirmed | `ASSUME: handlers will accept a suggested reserve` |
| RISK | something that could sink the project | `RISK: the policy system has no API` |
| ASK | an open question for the next call | `ASK: how many claims are total losses?` |
| DECIDE | something you agreed with them | `DECIDE: first version covers glass claims only` |

### Exercise 1.1 — TODO 1 and TODO 2

Implement `notes.parse()` and `notes.check()`. `check` reports four things a reviewer would push back on:

- a FACT or QUOTE with no `(who: ...)` source
- fewer than 10 facts across all calls
- no DECIDE line at all
- the latest call with no ASK, because every call should end with a next question

Then run `scopekit summary examples/shipfast` and read the two example calls. Notice what they contain that a pitch would never surface: the 9% of parcels with no carrier API, and the rule that nothing is sent without review.

---

## Lesson 2 — Success metrics people will sign

A success metric is useful only if everyone can tell, on a given day, whether it was met. `metrics.check()` enforces that each metric has:

- **a baseline measured today.** If nobody knows today’s value, measuring it is the first piece of work, not something to guess.
- **a direction and a target better than the baseline** (for an outcome metric)
- **a concrete way to measure it**: a report, a query, a sample, not “the dashboard”
- **an owner at the customer**, by name: someone on their side who will sign it
- **a date** in the future

And a set of metrics needs **one to three outcomes and at least one guardrail**: something that must not get worse. A guardrail’s target may equal its baseline (“CSAT stays at 4.1”) but must not be worse. For a claims desk, the obvious guardrails are **claims leakage** (money paid that should not have been) and **complaints**: a faster desk that pays wrong claims is a failure.

### Exercise 2.1 — TODO 3

Implement `metrics.check()`. Then write three candidate outcome metrics for the claims desk before your first call, and expect to throw at least two of them away afterwards.

---

## Lesson 3 — Sizing in ranges

The customer’s finance person will ask whether this is worth building. Answer with ranges, because in discovery you never know a number exactly. `sizing.size()` takes a low and a high value for each input and computes two cases:

- **low case:** every benefit at its low value and every cost at its high value
- **high case:** the opposite

Then net value per year and payback in months for each. `verdict()` says which of three things is true: it pays back within a year even in the low case; only in the high case (so find out which inputs are true, usually minutes saved); or not at all (narrow the scope or stop).

The ShipFast example lands in the middle case: payback between 5 and 16 months. Its first version therefore spends two weeks measuring time saved on past tickets before building the integration. That is what a sizing is for: it tells you what to find out first.

### Exercise 3.1 — TODO 4

Implement `size()`. Check your arithmetic against the comments in the test (they show the low and high cases worked by hand), then size the claims desk with the numbers from your calls. Write where every number came from as a comment in `sizing.yaml`.

---

## Lesson 4 — The one-page proposal

The proposal is what the customer forwards to the person who approves the budget, who will read it in two minutes. Eight sections, in order: **Problem, Who it is for, Success metrics, First version, Not in scope, Risks and assumptions, Plan and cost, What we need from you.**

`proposal.check()` enforces six rules:

1. all eight sections, in order
2. at most 650 words
3. the success metrics section names every metric in `metrics.yaml`
4. the first version states its length in weeks, and it is at most six
5. “Not in scope” is not empty
6. none of the vague words (seamless, leverage, AI-powered, best-in-class, and the rest)

The thin first version is the most important decision in the proposal. It should be **one claim type, one channel, one team**, with a handler reviewing everything, so it can ship in weeks and produce a measurement. Expanding to more claim types is the second proposal, not this one.

### Exercise 4.1 — TODO 5

Implement `proposal.check()` and run `scopekit check examples/shipfast`. Read the ShipFast proposal and notice how much it leaves out.

---

## Your capstone build this week

| Step | Work |
| --- | --- |
| 1 | Prepare: copy `templates/claims-desk` to `capstone/`. Read about first notice of loss, reserves, subrogation and claims leakage (one or two hours, enough to ask good questions). Write your call 1 plan. |
| 2 | **Call 1** with the head of claims: their day, the volume, what hurts. |
| 3 | **Call 2** with a claims handler and their team lead: the last three claims, step by step. |
| 4 | **Call 3** with IT and compliance: systems, data, where the data must stay, what a regulator would ask. |
| 5 | Problem statement (Writing task), metrics the head of claims signs, sizing, the proposal. `scopekit check capstone` passes. |

To run each call, say **“Start capstone discovery call 1”** (then 2 and 3) and record yourself. I play the insurer’s people consistently across the three calls, with real constraints, a few numbers they don’t know, and at least one thing they say in call 1 that turns out not to be true in call 3. Tag your notes afterwards from the recording.

---

## Role-play — the budget holder

Say **“Start Week 27 role-play”** after your proposal passes `scopekit check`. I play the insurer’s COO, who has read your one page and has 15 minutes. Expect: “Why glass claims and not total losses, where the money is?” “Your low case pays back in 16 months. Why should I take that?” “What happens to my handlers?” “What do you need from my team, really, in hours?” At the end, the COO approves, approves a smaller version, or declines, and I tell you which sentence in the proposal decided it.

## Decomposition case — the customer who already knows the answer

The head of claims opens call 1 with: “We want an AI that reads every claim and decides whether to pay it. The board has seen a demo from a competitor.” Fully automated claim decisions are regulated in many places, the data to judge them is spread across four systems, and the competitor’s demo used clean sample data.

Write how you would run the rest of that call: the questions you would ask, the thin first version you would steer towards, and how you would say no to full automation without losing the customer. Say **“Review my Week 27 case”** and paste it.

## Writing task — the problem statement

Write the problem statement for the claims desk in **150 words or fewer**, using only facts and quotes from your three calls (each with its source): who has the problem, what it costs them today in numbers, why now, and what is not the problem. Read it to the head of claims in the next role-play session and ask whether it is their problem in their words. If they correct it, it was not.

---

## Done when

- [ ] TODOs 1–5 pass: **13 passed**, and `scopekit check examples/shipfast` says “ready to send”
- [ ] Three discovery calls recorded and tagged, with at least 10 sourced facts and the contradiction between call 1 and call 3 found
- [ ] A 150-word problem statement in the customer’s words
- [ ] One to three outcome metrics and at least one guardrail, each with a measured baseline and an owner who agreed in a call
- [ ] A sizing in ranges with a source for every number, and you know which input decides the verdict
- [ ] A one-page proposal; `scopekit check capstone` says “ready to send”
- [ ] Role-play, case and problem statement done

*What I checked:* the 13 tests pass with the solutions, the starter shows 13 failed, a fresh install with the solutions copied in passes, ruff is clean, and the ShipFast example passes `scopekit check`. The sizing numbers in the tests were also worked by hand in the test comments. The example’s first draft claimed the low case paid back within a year; the sizing said 16 months, so the proposal was corrected. That is exactly the mistake this week’s tools are for.
