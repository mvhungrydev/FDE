# Week 26 — Phase project P4: land it in their VPC

**Phase 4 · Week 26 of 30 · about 22 hours (the whole week)**

P4 puts Phase 4 together: P3 running in a separate AWS account that plays the customer, where the only way out is Bedrock through a VPC endpoint, built entirely by Terraform with a role the customer granted you, observable from ticket to approved action, and operable by someone who is not you. This week’s topics, from the curriculum outline, are **runbooks** and **incident drills**: the difference between a system that runs and a system a customer can live with.

**What P4 must deliver** (from the curriculum’s P4 brief):

- everything created by Terraform, with an assumed role you were “granted” by the customer
- traces from ticket arrival to approved action, plus a cost-per-ticket dashboard
- a rollback you have actually run
- a runbook and a 30-minute architecture walkthrough recorded on video

**Starter pack:** `week26-p4ops.zip` (sent in our chat). The scaffold has five TODOs and shows **10 failed, 1 passed**. It covers the operations half of P4; the infrastructure half reuses Weeks 22–25.

---

## Lesson 1 — A rollback you can run at 3 a.m.

Rollback is the most important operation in P4, and the one most teams have never practised. `Rollback` does four things, and logs each:

1. **Find the target.** The last revision your release process marked *known-good* (an SSM parameter written after a canary is promoted), or else the newest revision of the same family *older* than the current one. “The previous revision” is not always good: after a failed canary, it may be the canary.
2. **Point the service at it** with `update_service`.
3. **Wait until it is steady:** one deployment, marked `PRIMARY`, on the target revision, with as many tasks running as desired. While the old deployment is still draining there are two deployments, and that is not done yet.
4. **Fail clearly** if it does not settle within the timeout, telling the operator to read the ECS service events.

The tests stub ECS and SSM with botocore’s `Stubber`, so they check the exact API calls: that a known-good value equal to the current revision is skipped, that a revision newer than the current one is never chosen, and that “two deployments, both running” is not mistaken for success.

### Exercise 1.1 — TODO 1 and TODO 2, then for real

Implement `target()` and `run()`. Then, in the customer account: deploy a good revision and mark it known-good; deploy a bad one (a prompt id that does not exist); run `scripts/rollback.sh "drill"` and time it from command to steady state. Write the time down. That is the number the customer will ask for.

- Hint

  List task definitions with `sort="DESC"` and filter by family and revision number rather than trusting the order alone: a family prefix like `p3-triage` also matches `p3-triage-canary`.

---

## Lesson 2 — Runbooks that are checked like code

A runbook is for someone tired, interrupted and unfamiliar with your code. Each P3 runbook has front matter (the alerts it covers, `page` or `ticket`, an owner, the date it was last reviewed) and six sections in order: **Symptoms, Impact, Diagnose, Mitigate, Verify, Escalate**.

`runbooks.check()` treats them like code, against `alerts.yaml` (the six alerts from Week 25):

- every alert has exactly one runbook, and no runbook covers an alert that does not exist
- every runbook has all six sections, in order, an owner and a severity
- every runbook was reviewed in the last 180 days
- every script a runbook tells you to run (`scripts/rollback.sh`, `scripts/preflight.sh`) exists

The last rule catches the most common runbook failure: a step pointing at a script that was renamed a year ago. Run `p4ops runbooks` in CI, and a renamed script fails the build instead of failing an engineer at 3 a.m.

The five shipped runbooks cover all six alerts. Read them critically: they are written for the deployment in Weeks 22–25, and yours will differ.

### Exercise 2.1 — TODO 3, then make them yours

Implement `check()`. Then edit every runbook to match your real deployment: real dashboard names, real log groups, real people to call. Add a runbook for one failure that has no alert yet, and add the alert.

---

## Lesson 3 — Incident drills

A drill is a planned incident: you break something in staging, the on-call person (not told which drill or when) responds using only the runbooks and dashboards, and you measure. `drills/README.md` has four:

| Drill | Fault | Should fire |
| --- | --- | --- |
| Bad release | a task definition with a prompt id that does not exist | fast error-budget burn |
| Endpoint broken | the app’s security group removed from the Bedrock endpoint | the Bedrock probe |
| Quiet quality drop | a draft prompt without the escalation rules; no errors at all | golden accuracy |
| Slow tool | a 6-second sleep in shipfast-mcp’s `get_shipment` | p95 latency |

The quiet quality drop is the one that matters most for AI systems, and the one most teams would miss: nothing errors, so only the golden-sample alert from Week 25 can catch it.

`drill.measure()` turns a timeline into the three numbers incident reviews use: **time to detect** (fault to alert), **time to acknowledge** (alert to a person on it) and **time to mitigate** (fault to users no longer affected). `grade()` compares them with targets (5, 10 and 30 minutes by default), and `postmortem()` writes a blameless skeleton with the numbers and the timeline filled in and the discussion sections left for the team.

### Exercise 3.1 — TODO 4 and TODO 5, then run two drills

Implement `measure()` and `postmortem()`. Then run at least two drills, including the quiet quality drop, with a friend or colleague as on-call if you can (otherwise run them yourself, a few days after writing the runbooks). Record each timeline, score it, and write the postmortem.

---

## Your P4 build

The operations scaffold is a third of P4. P4 is finished when all of this is done:

1. **Terraform for everything** in the customer account, applied through the vendor role from Week 23: network, endpoints, ECS cluster and service, ECR repository, the collector, dashboards and alarms (Week 25), the SSM known-good parameter, Secrets Manager entries. No console changes; `terraform plan` shows no drift.
2. **The image from the bundle** (Week 22), pushed to the customer’s ECR, deployed with the known-good revision recorded.
3. **Traces from ticket arrival to approved action:** extend Week 25’s trace so the approval (from the Week 20 graph, or P3’s approval queue) appears in the same trace as the triage, using a span link or the trace id stored with the proposal.
4. **The cost-per-ticket dashboard** with the monthly projection at ShipFast’s volume.
5. **A rollback you have actually run** (Exercise 1.1), with its timing.
6. **Runbooks and two scored drills** (Exercises 2.1 and 3.1).
7. **The 30-minute architecture walkthrough, recorded on video**: the accounts and roles, the network with no way out, the request path from ticket to approved action, the trace of a real ticket, the dashboard, a rollback, and one drill’s postmortem. Record it as if for the customer’s architecture review board.
8. **The self-hosted twin (optional but valuable):** the Week 22 Helm chart installing P3 into k3s from a private registry with the network cut off, released as an air-gapped bundle on GitHub. This is the piece that shows off your Artifactory and locked-down-environment experience.

### A schedule for the week

| Day | Work |
| --- | --- |
| 1 | TODOs 1–5; Terraform for the cluster, service, ECR and parameter; first deployment |
| 2 | Collector, dashboards and alarms as code; traces through to approval |
| 3 | Runbooks edited for the real deployment; a real rollback, timed |
| 4 | Two drills with postmortems; fixes from what they found |
| 5 | Record the walkthrough; README; tag `v1.0.0`; tear down or scale to zero |

---

## Role-play — the architecture review board

Say **“Start Week 26 role-play”**. I play Dana Whitfield, chair of ShipFast’s architecture review board, with their security lead and the head of support on the call. You present your recorded walkthrough live, in 20 minutes, then take questions such as: “Show me where data could leave our account.” “Your on-call is three people at your company: what happens on 26 December at 3 a.m.?” “How did you test your rollback, and how long did it take?” “What would you not let us change without talking to you?” At the end, Dana votes approve, approve with conditions, or reject, and I give you the reasons and the three answers that cost you most.

## Decomposition case — the drill that went badly

Your endpoint drill ran last night. The alert fired after 3 minutes, but nobody acknowledged it for 22: the page went to a phone in a desk drawer. The on-call engineer then followed the runbook, which said to run `scripts/preflight.sh`; the script ran in the wrong subnet and passed, so they spent 25 minutes looking at Bedrock. Time to mitigate: 61 minutes against a target of 30.

Write the blameless postmortem with `p4ops drill`: the timeline, the three numbers, at least three contributing factors (none of them “the engineer”), and actions with owners and dates. Then decide which of your actions would also catch this in a real incident and which only fix the drill. Say **“Review my Week 26 case”** and paste it.

## Writing task — the operations handover

Write a two-page handover for the customer’s operations team, as if your company’s engagement ends in a month: what P3 is, what pages and what does not, the first three things to do for each alert, what they can change themselves (prompts, thresholds, workers) and what needs your company, and how to roll back. Give it to someone who has never seen P3 and ask them to talk you through a rollback using only the handover. Every question they ask is a gap.

---

## Done when

- [ ] TODOs 1–5 pass: **11 passed**, and `p4ops runbooks` says “runbooks ready”
- [ ] Everything in the customer account comes from Terraform applied through the vendor role; `terraform plan` shows no changes
- [ ] One trace goes from ticket arrival to the approved action, and the cost dashboard shows cost per ticket and the monthly projection
- [ ] You ran a real rollback and wrote down how long it took
- [ ] The runbooks name your real dashboards, logs and people, and two drills have scored postmortems (one of them the quiet quality drop)
- [ ] The 30-minute walkthrough is recorded, linked from the README, and tagged `v1.0.0`
- [ ] The customer account is torn down or scaled to zero, with the cost of the week written in the README
- [ ] Role-play, case and handover done

*What I checked:* the scaffold’s 11 tests pass with the solutions, the starter shows 10 failed and 1 passed, a fresh install with the solutions copied in passes, ruff is clean, and the shipped runbooks pass `p4ops runbooks`. ECS and SSM were stubbed with botocore’s Stubber, so the rollback has not run against a real service. The drills, the Terraform, the collector and the recording are yours to do in AWS.
