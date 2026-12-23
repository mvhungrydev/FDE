# Flagship D — Supply Chain War Room

**Domain:** supply chain and logistics · **Headline skill:** an agent reasoning over an ontology and an optimiser · **About 75 hours** · **Start after:** Phase 3 (Phase 2 essential)

## The customer and the problem

A mid-sized manufacturer imports components through West and East Coast ports, assembles in Dallas and Atlanta, and ships to large customers. When a port closes or a supplier has a fire, the planning team spends two days in spreadsheets working out who is hit and what to do, and the answer is out of date by the time it is ready. They want to ask “What happens if Long Beach closes for a week?” and get, in minutes, which customers and products are hit, the best rerouting plan, and what it costs.

This is the most Palantir-like flagship: a model of the company’s world (the ontology: suppliers, ports, plants, lanes, customers, bills of materials) plus an optimiser that can **prove** the best plan, with an agent on top that asks the right questions of both. The non-negotiable rule: **every number comes from a tool, never from the model.**

**Starter pack:** `flagship-d-warroom.zip` (sent in our chat). Five TODOs; the starter shows **8 failed, 2 passed**. The company is synthetic; Milestone 1 grounds it in real freight data.

---

## Milestones

| # | Milestone | Hours | You can show |
| --- | --- | --- | --- |
| 1 | **Real flows.** Load the Freight Analysis Framework (FAF, from the Bureau of Transportation Statistics and FHWA) for the origin-destination flows and modes your lanes stand on, and calibrate lane costs and days against it. Keep the company synthetic. | 8 | a notebook tying each lane to FAF flows |
| 2 | **The ontology.** Move `network.yaml` into Postgres tables (suppliers, ports, plants, DCs, customers, lanes, BOMs) built by the Phase 2 pipeline, with tests for referential integrity. | 10 | a schema diagram and a passing pipeline |
| 3 | **Optimiser.** TODOs 1–3. Then add lead time: a plan that meets demand but arrives three weeks late is not a plan. | 12 | the hand-solved tiny network and the Long Beach plan |
| 4 | **Agent.** TODO 4, then Claude with `run_scenario` and two more tools you design (`explain_lane`, `compare_plans`). The final answer must pass `ungrounded()` or it is not shown. | 12 | five questions answered, every number traceable |
| 5 | **Evals.** TODO 5. Grow `scenarios.yaml` to 50, mixing port closures, supplier outages, capacity cuts and two-at-once disruptions. | 10 | an eval report: plan matches, explanation errors, ungrounded numbers |
| 6 | **Live triggers.** Poll National Weather Service alerts (`api.weather.gov`) for the counties around your ports and plants; a severe alert proposes a scenario for a planner to run. | 8 | an alert that opens a ready-to-run scenario |
| 7 | **War room UI and ship it.** A map of the network, the scenario result as a table and a short brief, and a planner’s approve button. | 15 | a public URL and a 5-minute demo |

---

## Lesson 1 — The ontology is the product

The agent is only as good as the model of the world it reasons over. In the starter that model is small: two products with bills of materials (a pump needs one C1 and two C2), three suppliers, two plants, two DCs, three customers and fourteen lanes, some through a named port.

`cut_off` answers the first question a planner asks, using reachability only: which customers can no longer get which products **at all**. A product reaches a customer if some plant that makes it can reach the customer and every component in its bill of materials can reach that plant. Close all three ports and every customer loses the pump (P1), because C2 only comes from Busan by sea, but the valve kit (P2) still flows, because its only component also comes by truck from Monterrey. That one sentence is worth more to a planner than any chart.

## Lesson 2 — An optimiser you can trust

“Is it cut off?” is not enough; the next question is “so what’s the best we can do, and what does it cost?” That is a **minimum-cost multi-commodity flow**, solved as a linear programme with OR-Tools’ GLOP solver. Five families of constraints:

1. **lane capacity**: everything on a lane fits in its (possibly disrupted) capacity
2. **supplier limits**: no supplier ships more of a component than it has
3. **plants**: components in cover what the plan makes, through the bill of materials; products out equal what is made, within capacity
4. **DCs**: goods in equal goods out
5. **demand**: delivered plus short equals demand, and every unit short costs the customer’s penalty

The objective is lane cost plus penalties. Before trusting it on the real network, the starter solves a **three-lane network you can check by hand** (the answer, 520, is worked out in the test’s comments), then closes its port and checks the new answer, 700. Do the same every time you add a constraint: a tiny case you can verify on paper, then the real one.

The Long Beach result is a good demo story: lane costs actually **fall** by $7,320 a week, because less is shipped, while total cost rises by $84,680, almost all of it penalties for 250 pumps that cannot be made. “It’s cheaper to run and much worse for customers” is exactly the kind of finding a planner needs said plainly.

Why OR-Tools: in my testing, PuLP 4.3.1 installed with no working solver, while OR-Tools’ GLOP worked straight from its wheel. Check again when you start; either is fine if its tests pass.

## Lesson 3 — No number without a tool

Models are fluent with numbers they did not compute. `ungrounded()` takes the agent’s final answer, extracts every number (“$84,680”, “250”, “12.5%”) and checks each against every number in the tool outputs and the question. An answer with an ungrounded number is not shown to the planner; it goes back to the agent with the list. Rounding is the common failure: “about $85,000” is ungrounded, and that is the point. The planner must be able to find every number in a tool result.

---

## Ship it

- **AWS:** the API and UI on ECS, Postgres on RDS for the ontology, scenario runs as background jobs (SQS plus a worker) because big networks take time to solve, Bedrock for the agent. Reuse Week 25’s traces: one trace per scenario, with the solve time.
- **Self-hosted:** `docker compose` with Postgres, the API, the worker and Ollama.

---

## Role-play — the VP of operations

Say **“Start Flagship D role-play”**. I play the VP of operations and the head of planning, mid-crisis: a strike has closed both California ports. Expect: “Give me one number: how bad is this?” “Why are you shorting our biggest customer instead of the small one?” (the penalties) “Can we air-freight it?” (a lane that does not exist yet) “How do I know the optimiser isn’t wrong?”

## Decomposition case — the plan nobody follows

The war room has been live for three months. Planners run scenarios, then ignore the recommended plans and do what they always did. Work out why that might be (missing constraints the optimiser doesn’t know, penalties nobody agreed, plans that are technically optimal but impossible to execute, trust), how you would find out which, and what you would change in the ontology, the optimiser or the product. Say **“Review my Flagship D case”** and paste it.

## Writing task — the disruption brief

Write the one-page brief the war room produces for the VP when a scenario is run: what happened, who is hit (customers and products, in units), the recommended plan and its weekly cost, the alternatives considered, and the decisions needed today. Every number in it must pass `ungrounded()`.

---

## Done when

- [ ] Starter TODOs 1–5 pass: **10 passed**; `warroom eval` proves all five scenarios
- [ ] The network grounded in FAF flows and stored as a tested Postgres ontology
- [ ] Lead time in the optimiser, with a hand-checked tiny case for every new constraint
- [ ] An agent whose answers always pass `ungrounded()`, with three tools
- [ ] 50 proved scenarios; the agent reaches the proved plan on all of them
- [ ] Weather alerts proposing scenarios; deployed on AWS and self-hosted
- [ ] Role-play, case and disruption brief done; a 5-minute demo recorded

*What I checked:* the 10 tests pass with the solutions, the starter shows 8 failed and 2 passed, a fresh install with the solutions copied in passes, ruff is clean, and `warroom eval` proves all five scenarios. The tiny network’s answers (520 and 700) were worked out by hand before the test was written. FAF, the weather API and Claude were not called here.
