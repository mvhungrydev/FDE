# Week 30 — Handover and adoption

**Phase 5 · Week 30 of 30 · about 22 hours**

A system nobody uses is a failed engagement, however good the code. The last week of the capstone is about the two things that decide whether the claims desk survives after you leave: **are people actually using it**, and **can the customer run it without you**. Then you turn the whole engagement into the 10-minute story that gets you hired.

**Capstone deliverables this week** (from the curriculum): **docs, a training session, adoption metrics, a postmortem, and a 10-minute recorded demo for your portfolio.**

**Starter pack:** `week30-adoptkit.zip` (sent in our chat). Five TODOs; the starter shows **7 failed**. Read `START-HERE.md` first: `README.md` is the worked example of a handover README and is itself checked.

> **Two role-plays are required this week, not optional.** The training session and the engagement postmortem are both run with me playing the insurer’s people. Say **“Start Week 30 training”** on day 3 and **“Start Week 30 postmortem”** on day 4, and record both.

---

## Lesson 1 — Adoption is a metric, not a feeling

The head of claims will say the pilot “went well”. That is not evidence. `adoptkit report` reads the desk’s decision log and prints, per week:

- **active handlers**: how many people decided at least one claim through the desk
- **decisions** and **coverage**: the share of *all* glass claims (from the claims system, phone included) that went through the desk. Coverage is the honest number: a busy queue can still be a small share.
- **median hours from email to decision**, compared with the 52-hour baseline from discovery

The four invented pilot weeks in the starter look like a real rollout: two handlers in week 1, all five by week 4, coverage from 19% to 62%, median time from 17 hours to about 7.5. Week 4 is slightly *slower* than week 3. Do not hide that in the demo; explain it (more handlers, more learning).

Two details in TODO 1 matter: decisions are counted in the week they were **decided**, not received (a claim received on Sunday and decided on Monday belongs to the new week), and coverage is 0 rather than an error when the claims system has no count for a week.

### Exercise 1.1 — TODO 1

Implement `weekly()`. Then replace the invented data with your desk’s real decision log from the Week 29 deployment, and get the weekly glass-claim counts from the claims system, not from the desk.

---

## Lesson 2 — Overrides: where the desk and people disagree

An **override** is a decision where the handler did not accept what the desk proposed: a paid amount different from the proposal, or a decline the desk did not propose. Claims keyed in by hand had no proposal, so they never count.

The override rate per handler is the most useful number you will hand over. A handler with a very high rate is telling you something, and it is usually one of three things: they know something the desk does not (a rule to add), the desk is wrong for a kind of claim they handle (a golden-set gap), or they do not trust it yet (a training gap). In the pilot data, one handler overrides 39% of 23 decisions, mostly cutting payouts by 20%. Find out which of the three it is before the training session, by sitting with them for an hour.

`overrides()` only flags handlers with at least 10 decisions: one override out of one decision is noise, not a pattern.

### Exercise 2.1 — TODO 2 and TODO 3

Implement `overridden()` and `overrides()`. Then read the notes on every override in your real log, group them by reason, and turn the top reason into either a check, a golden-set case or a training point.

---

## Lesson 3 — Handover documents and the training session

Three documents, each for a different reader, and `adoptkit handover` checks that each has its required sections and no leftover TODO or TBD:

| Document | Reader | Required sections |
| --- | --- | --- |
| `README.md` | the engineer who inherits it | What it does, How to run it, How to roll back, Who to call |
| `docs/handler-guide.md` | claims handlers | The queue, Deciding a claim, When the desk is wrong, Getting help |
| `docs/operations.md` | the insurer’s cloud team | Alerts, Runbooks, Changing thresholds, Cost |

It also checks that every CLI command appears in the README. The test that matters is human, though: give each document to its reader and watch them use it without you.

**The training session** (45 minutes, recorded, for all handlers and team leads):

1. Why the desk exists, in the head of claims’ words, with the pilot numbers (5 min)
2. A live walk through four claims, one per route (15 min)
3. Each handler decides two practice claims on staging while you watch (15 min)
4. “When the desk is wrong”: how to override, why notes matter, who to tell (5 min)
5. Questions (5 min)

### Exercise 3.1 — TODO 4

Implement `check_docs()`, rewrite the three documents for your deployment, and run the training session in the role-play below.

---

## Lesson 4 — The 10-minute portfolio demo

This recording is what a hiring manager at an AI lab or Palantir-style company will actually watch. It tells the engagement as a story, not a tour of the code. `docs/demo-plan.yaml` plans it in segments, and `check_demo()` enforces five rules:

1. at most 10 minutes in total
2. open with the customer’s problem
3. end with what happens next
4. at least one result segment with a measured number
5. no segment longer than 4 minutes

The worked example follows the shape that works: the vague email, a claim end to end, the hard cases, the measured result (52 hours to 7.5, 62% coverage), what you would do differently, and what comes next. Every number you say must come from `adoptkit report` or the eval report, never from memory.

### Exercise 4.1 — TODO 5, then record

Implement `check_demo()`, write your plan, rehearse it twice against a timer, then record it. Put the video at the top of the capstone repository’s README, above the architecture diagram.

---

## Your week

| Day | Work |
| --- | --- |
| 1 | TODOs 1–3; real decision log; adoption report; an hour with the handler who overrides most |
| 2 | TODO 4; the three documents rewritten and tested on their readers |
| 3 | Training session (role-play), recorded |
| 4 | Engagement postmortem with the head of claims (role-play), from `docs/engagement-postmortem.md` |
| 5 | TODO 5; record the 10-minute demo; final README; tag `v1.0.0` on every capstone repository |

This is also the curriculum’s last job-prep week: **apply, starting with your three least-preferred companies as live practice**, with the capstone demo linked from your CV.

---

## Role-play — training and the postmortem

Two sessions this week:

- Say **“Start Week 30 training”** to run the 45-minute session. I play five handlers: one keen, one sceptical veteran, one who missed the pilot, the handler with the high override rate, and a team lead worried about blame when the desk is wrong.
- Say **“Start Week 30 postmortem”** to run the blameless engagement postmortem with the head of claims and their IT lead. We fill in the outcome table against the Week 27 success metrics first, then what went well and badly, and leave with dated actions.

## Decomposition case — the desk nobody uses

A different insurer’s pilot: the desk was deployed on time and passed every eval, but after six weeks coverage is 11% and falling. Two handlers use it; the rest say it is “slower than doing it myself”. The head of claims is about to cancel the contract.

Write how you would find out what is going on in one week, what data you would look at first (and what `adoptkit` would show you), three likely causes and how you would tell them apart, and what you would say to the head of claims on Monday. Say **“Review my Week 30 case”** and paste it.

## Writing task — the engagement write-up

Write the one-page case study that goes with the demo video on your portfolio: the customer problem (invented insurer, real shape), what you built in four weeks, the measured results, one hard decision and why you made it, and what you would do differently. No tech stack list; the reader can see that in the repo. This is the page you will send with every application.

---

## Done when

- [ ] TODOs 1–5 pass: **7 passed**; `adoptkit handover` says “ready to hand over”
- [ ] A weekly adoption report from the real decision log, with coverage from the claims system’s counts
- [ ] Override reasons read and grouped; the top reason turned into a check, a golden case or a training point
- [ ] Three handover documents, each tested on its reader
- [ ] The training session and the engagement postmortem done, both recorded
- [ ] The 10-minute demo recorded and at the top of the capstone README; every repository tagged `v1.0.0`
- [ ] The case study written, and your first three applications sent

*What I checked:* the 7 tests pass with the solutions, the starter shows 7 failed, a fresh install with the solutions copied in passes, ruff is clean, `adoptkit handover` passes on the worked example, and `adoptkit report` gives the pilot numbers quoted above. The pilot data is invented (generated with a fixed seed), so the numbers show how the report reads, not how a real pilot goes. My first demo plan used a YAML line that started with a quotation mark and would not parse; it is fixed, and worth remembering when you write yours.

---

**That is the end of the 30 weeks.** You now have four portfolio projects and a capstone that tell one story: integrate, model, build AI, deploy, hand over.
