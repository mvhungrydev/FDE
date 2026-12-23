# Flagship F — Delay Desk

**Domain:** aviation · **Headline skill:** an agent plus a model you train yourself · **About 70 hours** · **Start after:** Phase 3

## The customer and the problem

A regional airline’s operations control centre asks two questions every day. Looking back: “Why was LS1053 almost an hour late?” (usually the answer is “because the aircraft was late coming in, because of weather in Dallas three flights earlier”, and finding that takes an analyst half an hour). Looking forward: “Which of tomorrow’s flights are most at risk?” so they can protect connections and crews.

This flagship pairs an agent with **a model you train yourself**, which is what makes it different from the others: the agent traces and explains, and calls your delay-risk model as a tool. The two things an interviewer will probe are whether your explanations agree with what the airline actually reported, and whether your model’s score is honest.

**Starter pack:** `flagship-f-delaydesk.zip` (sent in our chat). Five TODOs; the starter shows **9 failed**. The flights are synthetic but shaped like BTS records, with delays that really propagate along each aircraft’s day; Milestone 1 swaps in the real data.

---

## Milestones

| # | Milestone | Hours | You can show |
| --- | --- | --- | --- |
| 1 | **Real data.** Download a year of the BTS “Reporting Carrier On-Time Performance” data from TranStats, for one or two carriers, with tail numbers and the five delay-cause columns. Load into DuckDB. | 8 | row counts by month matching the BTS summary |
| 2 | **Delay chains.** TODOs 1–2 on the real data. Read 20 chains by hand and write down where the simple rule is wrong (an aircraft swap, a cancelled leg, an overnight). | 10 | ten explained chains and a list of known gaps |
| 3 | **The model.** TODOs 3–4, then features from METAR and TAF weather (aviationweather.gov: forecast only, never the observation after departure) and airport congestion. Calibrate the probabilities. | 14 | test AUC, a calibration plot, and the baseline beaten |
| 4 | **The agent.** Claude with three tools: `trace_delay`, `predict_risk`, `airport_weather`. Live positions from the OpenSky Network API for “where is the inbound aircraft now?” | 12 | five questions answered from tools |
| 5 | **Evals.** TODO 5 on 200 delayed flights, then the model evaluated month by month to show it holds up over time. | 10 | the agreement report and monthly AUC |
| 6 | **Ship it** with a nightly pipeline, and record a 5-minute demo. | 14 | a URL and the video |

---

## Lesson 1 — Delay chains

An aircraft flies several legs a day, and a late arrival eats into the scheduled turn before its next departure. Whatever is left over is carried into the next leg, and BTS records it on that leg as **late aircraft delay**. `trace()` follows that backwards: inherited lateness is the previous leg’s arrival delay minus the scheduled turn, and the chain continues while it is at least 15 minutes. The first leg that did not inherit enough is the **root**, and its own reported causes say why the day went wrong.

The starter’s real example: LS1053 landed 56 minutes late. It inherited 59 minutes from LS1052 (149 late, 90-minute turn), which inherited 37 from LS1051 (82 late, 45-minute turn), which was late because of weather. Check those numbers yourself from the data before you implement TODO 1.

Look closely at LS1052 in that chain: it inherited 37 minutes but also added 72 minutes of carrier delay of its own. “The root cause was weather” is true and incomplete. The explanation the operations centre needs names every leg that added delay, not just the first; that is your first improvement once the starter passes.

## Lesson 2 — Agreeing with what was reported

Airlines report a cause for every flight that arrives 15 or more minutes late, split into five categories: carrier, weather, national aviation system (air traffic), security and late aircraft. Those reports are your ground truth for explanations. `agrees()` is strict on purpose: “late aircraft” agrees only when the desk found lateness carried in, and any other reported cause agrees only when the desk named it as the root and the flight did not inherit the delay.

On the starter’s data the desk agrees 94% of the time across 200 delayed flights, and the disagreements teach you something. Most are flights that carried in some lateness but had even more air-traffic delay of their own, so the airline reported air traffic. The desk is not wrong about the chain; it is answering a different question. Decide which question your users are asking before you tune anything.

## Lesson 3 — A model score you can defend

Two mistakes make delay models look far better than they are:

- **Leakage:** using anything known only after the flight left, such as departure delay, arrival delay, the cause columns, or anything derived from them. `check_features()` refuses them by name, and `train()` will not run with them.
- **A random split:** flights on the same day share weather and congestion, so shuffling them into train and test lets the model peek at the answers. `split_by_time()` trains on September to mid-November and tests on the rest.

With both rules in place, the starter’s gradient-boosted model reaches a test AUC of about 0.77 on future flights, against a late base rate of 17%. Drop the aircraft-day features (leg of day, scheduled turn) and the weather forecast flag, and it falls to about 0.56. Saying which features carry the signal, and why, is a better interview answer than any single score.

---

## Ship it

- **AWS:** a nightly pipeline (EventBridge plus a container task) that downloads new BTS data and weather into S3, queried with Athena; the model retrained monthly and stored with its evaluation report; the agent on ECS with Bedrock.
- **Self-hosted:** `docker compose` with DuckDB instead of Athena, the API, the UI and Ollama.

---

## Role-play — the operations control manager

Say **“Start Flagship F role-play”**. I play the duty manager of the operations control centre and an analyst who has done this by hand for ten years. Expect: “Your tool says weather; the crew says it was a late fuel truck. Who’s right?” “Tomorrow’s top ten at-risk flights: what do I do with that list?” “How often is the risk score wrong?” “Can it decide which flight to cancel?” (no)

## Decomposition case — the model that stopped working

The risk model was excellent in testing. In December, the operations centre says its top-ten list is useless. Work out what might have changed (holiday schedules, winter weather the training data barely contains, a new route, a fleet change), how you would detect each from the data you already have, and what you would put in place so you hear about it before the customer does. Say **“Review my Flagship F case”** and paste it.

## Writing task — the model card

Write a one-page model card for the delay-risk model: what it predicts and for whom, the data and time period, the features and the ones deliberately excluded, test results with the split explained, known weak spots (months, airports, conditions), and how often it is retrained and checked.

---

## Done when

- [ ] Starter TODOs 1–5 pass: **9 passed**; `delaydesk eval` shows 94% on the sample
- [ ] A year of real BTS data with tail numbers loaded; 20 chains read by hand with the gaps written down
- [ ] Explanations that name every leg that added delay, not only the root
- [ ] A calibrated model with forecast-only weather features, a time-based split and a monthly evaluation
- [ ] An agent with trace, risk and weather tools; agreement with reported causes on 200 real delayed flights
- [ ] Deployed with a nightly pipeline on AWS, and self-hosted
- [ ] Role-play, case and model card done; a 5-minute demo recorded

*What I checked:* the 9 tests pass with the solutions, the starter shows 9 failed, a fresh install with the solutions copied in passes, ruff is clean, and the commands give the numbers quoted above (94% agreement; AUC 0.767 with all features and 0.561 without the aircraft-day and forecast features). The three-leg chain was checked by hand against the data. BTS, aviationweather.gov, OpenSky and Claude were not called here.
