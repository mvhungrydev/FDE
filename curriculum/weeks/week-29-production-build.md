# Week 29 — Production build

**Phase 5 · Week 29 of 30 · about 22 hours**

The customer liked the prototype. This week it becomes something an insurer can actually run: measured on a golden set, deployed into their account, monitored, and signed off by their security team. And on Wednesday, as promised in the capstone brief, the customer changes a requirement.

**Capstone deliverables this week** (from the curriculum): **evals, deployment into the customer account, monitoring, security sign-off.**

**Starter pack:** `week29-claimprod.zip` (sent in our chat). Six TODOs; the starter shows **10 failed**. It depends on your Week 28 claimdesk, installed from your GitHub repo at tag `v0.1.0`.

> **Role-play is required this week, not optional.** Security sign-off happens in a role-play with me playing the insurer’s security lead and compliance officer; the week is not done until you have it. On day 5, say **“Start Week 29 role-play”** with your `signoff.yaml` and threat model.

---

## Lesson 1 — A golden set and a release gate

The golden set is a file of real-looking FNOL emails, each **labelled by a handler** with the correct fields and the correct route. Never let the model being tested write the labels. The starter has eight; grow it to at least 50 this week, built from the emails you wrote in Week 28 plus the ugly cases the demo surfaced.

`claimprod eval` runs the whole desk on every golden email and reports two things:

- **Field accuracy** for each scored field. A failed extraction counts as wrong on *every* field, otherwise a model that gives up on hard emails looks more accurate than one that tries.
- **Route accuracy**, with each mistake graded. A **critical** mistake is one where money moves on one click (a wrong fast track) or fraud is missed (an SIU case routed anywhere else). Every other mistake is **minor**, because a person still reviews the claim.

`gate()` turns the report into a yes or no, using `thresholds.yaml`, which you agree with the head of claims. Its rules, in order: no critical routing errors, route accuracy at or above the threshold, extraction failures at or below the limit, and each field at or above its minimum.

Run the regex baseline now:

```
field accuracy: policy_id 75%, loss_date 75%, amount 75%, document 75%, vin 75%
exact 75%; extraction failures 2; route accuracy 75%
  minor    fnol-005: expected decline_review, got handler
  minor    fnol-008: expected fast_track, got handler
```

It fails the gate on seven counts: one email says “yesterday” instead of a date, and one receipt writes “Total: $180.00” instead of “Total USD”. It is supposed to fail. Your job this week is to show Claude passing the same gate on 50 emails.

### Exercise 1.1 — TODOs 1–3

Implement `score_fields`, `severity` and `gate`. Then grow the golden set to 50, run `claimprod eval --claude`, and fix what fails, by changing the prompt or the checks, never the labels. Commit every eval run’s output so the customer can see the trend.

- Hint

  When Claude gets a field wrong, read the email before touching the prompt. About half the time the label is ambiguous; settle those with the handler and write the rule into the golden set’s README.

---

## Lesson 2 — Deploying into the customer account

This is P4 again, with a new workload, so reuse it rather than rebuild it:

- **Week 22:** the offline bundle and the image built with no network
- **Week 23:** the vendor role, Bedrock through the VPC endpoint, the preflight
- **Week 25:** traces, cost per claim, burn-rate alerts, the canary
- **Week 26:** rollback, runbooks, drills

What is new for claims:

- **The real systems.** Replace the CSV and JSON stand-ins with real clients behind the same `PolicyStore` and `ClaimsAPI` interfaces: the warehouse through a read-only database role, and the claims SaaS with a scoped API token in Secrets Manager. Week 28’s interfaces mean nothing else changes.
- **The mailbox.** Claims arrive in a shared mailbox; poll it (or subscribe to new-mail events) and keep the original message for the audit trail.
- **New metrics:** claims per route, time from email to decision, handler overrides of the proposed amount. Overrides are your early warning: a rising override rate means the desk and the handlers disagree.
- **A canary by claims, not by traffic:** run the new version in shadow on all claims for a week (it proposes, nobody sees it) and compare its routes with the live version’s before switching.

---

## Lesson 3 — The requirement change

On Wednesday, the head of claims forwards a note from compliance:

> From now on, every declined or reduced glass payout needs a letter that cites the specific policy clause it relies on, sent within 15 business days of the decision.

(This is an invented rule for the capstone; real requirements vary by state and insurer.) A requirement change in week 29 of a 30-week engagement is normal. Handle it the FDE way: confirm it in writing, estimate it, say what moves, then build it.

`letters.py` holds the change:

- **When a letter is needed:** a decline, or a payout below the claimed amount less the deductible. Paying in full less only the deductible needs no letter.
- **What it cites:** the clause behind each finding (cancelled → GEN-4.3, outside the policy period → GEN-2.1, no glass cover → G-1.1, over the limit → G-3.1, wrong vehicle → G-4.1, late notice → GEN-6.2), plus G-3.2 when a deductible was taken from a reduced payout.
- **What it refuses:** a letter with no clause at all, or one citing a clause that is not in the policy wording. Both are compliance failures the customer would discover only in a complaint.
- **When it is due:** 15 business days after the decision, skipping weekends and the insurer’s holidays.

### Exercise 3.1 — TODOs 4 and 5

Implement `business_days_after` and `letter`, then hook `letter()` into claimdesk’s decide step so that every decline and reduction produces one, stored with the decision. Show the head of claims three generated letters before Friday.

---

## Lesson 4 — Security sign-off

The insurer’s security lead will not let the desk go live until each risk has a control with evidence. `security/signoff.yaml` is that conversation written down, and `signoff.check()` holds it to these rules:

- every control has an owner and evidence: a file in the repo or an https link
- no control is still `open`
- an `accepted_risk` names who accepted it and a future `until` date, so it comes back for review
- every category in the **OWASP Top 10 for LLM Applications (2026)** is covered by a control or marked not applicable with a reason

The starter’s sign-off passes, and is honest about one gap: there is no automatic hard spending cap yet, accepted by the head of claims IT until March 2027. Rewrite every control for your real deployment; the evidence must be yours.

### Exercise 4.1 — TODO 6

Implement `check()`, then walk the security lead through the sign-off in the role-play below.

---

## Your build this week

| Day | Work |
| --- | --- |
| 1 | TODOs 1–3; golden set to 30; first Claude eval run |
| 2 | Real `PolicyStore` and `ClaimsAPI` clients; mailbox ingestion; Terraform into the customer account through the vendor role |
| 3 | The requirement change arrives: confirm, estimate, TODOs 4–5, letters in the decide step |
| 4 | Golden set to 50; the gate passes with Claude; dashboards and alerts for the new metrics; shadow run starts |
| 5 | TODO 6; security sign-off review; release behind the canary |

---

## Role-play — the security review

Say **“Start Week 29 role-play”** with your `signoff.yaml` and threat model. I play the insurer’s security lead and their compliance officer. Expect: “Show me an email that tries to change the amount, and what happens.” “Where exactly are claimants’ names stored, and for how long?” “Who can approve a payout, and how would I know if someone approved their own?” “Your hard cap is an accepted risk. What is the worst day that allows?” You leave with sign-off, conditional sign-off with dated actions, or a list of blockers.

## Decomposition case — the requirement change

Write the reply to the compliance note. It must restate the requirement in your own words with the questions it leaves open (does a declined repeat claim referred to SIU get a letter from the desk?), estimate the work in days, say what moves to make room for it, and say what you will show on Friday. Then decide: is the change part of this engagement’s fixed price, or a change request? Say **“Review my Week 29 case”** and paste it.

## Writing task — the eval report

Write a one-page eval report for the head of claims: the golden set (size, who labelled it, how it was built), the results by field and route with the trend across runs, every critical error ever found and what fixed it, and what the gate does not measure. Write it so a non-engineer can decide whether to go live.

---

## Done when

- [ ] TODOs 1–6 pass: **10 passed**; `claimprod signoff` says “pass”
- [ ] A golden set of at least 50 handler-labelled emails, and `claimprod eval --claude` passes the gate
- [ ] The desk runs in the customer account against real policy and claims clients, from the mailbox, through the canary
- [ ] Dashboards and alerts for routes, time to decision, overrides and cost per claim
- [ ] The requirement change built: every decline and reduction produces a cited letter with a due date
- [ ] Security sign-off reviewed in the role-play, with every condition dated
- [ ] Role-play, case and eval report done

*What I checked:* the 10 tests pass with the solutions, the starter shows 10 failed, a fresh install with the solutions copied in passes, ruff is clean, `claimprod signoff` passes, and `claimprod eval` with the regex baseline gives the results shown above and fails the gate. I counted the 15-business-day deadline by hand (21 December 2026 to 13 January 2027, skipping 25 December and 1 January) before writing the test. Claude has not been run on the golden set here, and nothing has been deployed: both are yours this week. While testing, the starter depended on my local copy of Week 28; the zip points at `github.com/mvhungrydev/claimdesk` tag `v0.1.0`, which you create.
