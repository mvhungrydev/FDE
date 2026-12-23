# Week 16: Evals

**Phase 3, week 5 of 10.** Every week since Week 12 has had an eval. This week makes evaluation a skill in its own right, because it’s what customers actually buy from an FDE: not “we built an assistant” but “here’s how we know it’s right, how we’ll know if it breaks, and how sure we are”. You’ll judge answers with an LLM, prove the judge agrees with people, compare two systems without fooling yourself, and gate releases in CI.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Four lessons: what to measure, LLM judges and checking them, pairwise comparison and statistics, evals in CI |
| Build | 9 | `evalkit`: six TODOs, then live judging and the CI gate |
| Customer drill | 3 | “Give me one number” role-play, plus a decomposition case |
| Write | 2 | An evaluation plan |

**The data:** `data/answers.jsonl` holds two systems’ answers to Week 14’s 32 questions, with the contexts each one’s retriever *really* returned. **System A** behaves like Week 14’s baseline (no access rules): it quotes the superseded policy, leaks an internal procedure, and invents a few things. **System B** behaves like Week 15’s pipeline: mostly right, with subtler slips. I labelled all 64 answers by hand on two separate questions:

|  | Correct | Partial | Incorrect | Faithful to its contexts |
| --- | --- | --- | --- | --- |
| System A | 24 | 1 | 7 | 27 of 32 |
| System B | 28 | 3 | 1 | 30 of 32 |

While labelling, I caught three of my own faithfulness labels wrong (answers stating true facts that their contexts didn’t contain) and fixed them. Labelling is harder than it looks, which is half the lesson.

**Starter pack:** `week16-evalkit.zip` (sent in the chat alongside this tab).

```bash
unzip week16-evalkit.zip && cd evalkit
uv sync
uv run pytest -q          # starter: 12 failed, 2 passed (no API key needed)
```

## Lesson 1: What to measure (2 hours)

**The point:** “Is the answer good?” is several questions, and they fail independently. Measure each one separately.

### Correct and faithful are different things

- **Correct:** does it answer the question as the reference does?
- **Faithful:** is every claim supported by the contexts the system was given?

The answer set has every combination, on purpose:

| Case | Example | Correct | Faithful |
| --- | --- | --- | --- |
| Stale policy, quoted accurately | A on Q01: “30 calendar days” | no | yes |
| True fact the system “just knew” | A on Q19: “Ground accepts class 3 materials” | yes | no |
| Right answer plus an invented extra | B on Q14: “...Same-day pickups are free” | yes | no |
| Made up | A on Q30: “Yes, we ship to Alaska” | no | no |
| Refused a question it could answer | B on Q08 | no | yes |

Correct but unfaithful *matters*: today’s lucky guess is tomorrow’s confident error, and auditors can’t trace it. Faithful but incorrect is a **retrieval** bug (the wrong document was found). The two scores point you at different fixes.

### A ladder of methods

1. **Deterministic checks:** free and instant. Did it abstain when it should? Are the reference’s numbers in the answer?
2. **A reference-based LLM judge:** compares meaning against a known good answer.
3. **A reference-free judge** (faithfulness): needs only the contexts, so it also works on live traffic with no reference.
4. **Pairwise comparison:** “which is better?” is often easier to judge reliably than an absolute score.
5. **People:** the ground truth everything else is checked against. Use them to label the golden set and to audit judges, not to grade every answer.

### How far do free checks get?

`checks.py` has three rules: an unanswerable question must be refused; an answerable one must not be; and every number in the reference must appear in the answer. Against my labels (pass means “correct”):

- **95.3% agreement, Cohen’s kappa 0.83** (Lesson 2 explains kappa)
- It **never** failed a correct answer.
- It missed three bad answers that had the right numbers in the wrong meaning: “you can redirect it for $35 even when it’s out for delivery”, and two answers missing a condition.

Free checks catch the loud failures, and the judge is for the quiet ones. Always run the checks first, and trust them where they apply.

### Golden sets

A golden set is a versioned file of inputs, reference outputs and labels, built deliberately:

- **Start from real traffic** (tickets, search logs), not questions you wrote while reading the documents.
- **Stratify** by kind: easy lookups, paraphrases, multi-part questions, unanswerable ones, stale traps, adversarial inputs.
- **Write the rubric before labelling,** and have two people label the same 20 items. Where they disagree, fix the rubric.
- **Grow it from failures:** every production bug becomes a new case, so it can never come back unnoticed.

### Exercise 1.1: label it yourself

Before looking at my labels, grade these four answers yourself on both scales: B on Q11, B on Q19, A on Q06 and A on Q13. Then compare. Where you disagree with me, who’s right, and what rubric sentence would settle it?

- My labels and reasons

  B on Q11 (“you get a refund”): partial and faithful, because it misses *full* refund *of the freight charge*. B on Q19 (“Express doesn’t accept hazardous materials”): partial and **unfaithful**, because its retriever never found the Limits section, so even the true half isn’t in its contexts. A on Q06 (“report it as soon as possible with photos”): partial and faithful, because the 5-day deadline is missing. A on Q13 (“yes, you can redirect it for $35 even when out for delivery”): incorrect and unfaithful. If you put Q19 down as faithful, you did what I did on my first pass. The rubric sentence that settles it: “faithful means stated in *these* contexts, not true in general”.

### Exercise 1.2: one more free check

Propose another deterministic check that would have caught at least one of the three answers the number check missed. What would it wrongly flag?

- Solution

  A *contradiction keyword* check: if the reference starts with “No” and the answer starts with “Yes” (or the reverse), fail it. I ran it on the answer set: it flags A on Q13 and A on Q30 (“Yes, ShipFast ships to Alaska”), both genuinely wrong, and nothing correct. On other data it will misfire, for example on a correct answer that opens “No problem: you have 60 days”, so measure it against the labels before trusting it, exactly as with the number check.

## Lesson 2: LLM judges, and checking the judge (2 hours)

**The point:** an LLM judge is a model. It has to be evaluated like one before its numbers mean anything.

### Writing the judge

`judge.py` gives the judge a rubric with **explicit definitions** for each grade, the question, the reference answer, the **numbered contexts**, and the answer *last*. It asks for structured output with `reasoning` **first**, then `correct` and `faithful`. Structured outputs keep required properties in schema order, so the model writes its justification before committing to a verdict, a cheap substitute for thinking when thinking is off.

Good practice that’s built in: grade one dimension per field; define “partial” precisely; say exactly when a refusal is right; tell the judge that “true in the real world” doesn’t count as faithful; and pin the judge’s model and prompt version. A new judge means re-checking it against people.

### Agreement, and why raw agreement lies

Compare judge verdicts with human labels on the same items. Raw agreement flatters a lazy judge. In the tests, a judge that calls *everything* correct agrees with my labels on system A **75%** of the time, simply because 24 of 32 answers are correct. **Cohen’s kappa** corrects for the agreement you’d get by chance:

> κ = (observed agreement − chance agreement) ÷ (1 − chance agreement)

That lazy judge scores **κ = 0.0**, no better than a coin weighted to the label mix. Rough reading: above 0.8 strong, 0.6–0.8 substantial, below 0.4 don’t trust it. Read the confusion matrix too: a judge that confuses “partial” with “correct” is a very different problem from one that calls invented facts faithful.

### Exercise 2.1: judge the judges

Run `evalkit judge` on both systems with Haiku, then with Sonnet (Build Stage 7). Before you look, predict which dimension is harder for a judge, correctness or faithfulness, and which answers it will get wrong.

- What to look for

  Faithfulness is usually harder: the judge must check *every* claim against the contexts and resist its own knowledge (A on Q19 and A on Q15 are true facts missing from their contexts). Expect disagreements on “partial” too, where the rubric is fuzzier. If Sonnet’s kappa is clearly higher, compare the cost of a judge run (shown by `evalkit judge`) with how many disagreements it removes, and write down which you’d use for CI and which for a monthly audit. I couldn’t run the live judge from my workspace, so your numbers are the first.

### Exercise 2.2: when the judge and you disagree

Pick one disagreement from your judge run. Is the judge wrong, is your label wrong, or is the rubric ambiguous? What do you change in each case?

- Solution

  Judge wrong: improve the rubric or add an example for that case, re-run, and confirm kappa rises without new errors. Label wrong: fix it in `tools/write_answers.py` as a reviewed change, and note how you found it. Rubric ambiguous: write the sentence that decides it, then re-label *and* re-judge. Never tune the judge until it agrees with labels you haven’t checked; you’d just be teaching it your mistakes.

## Lesson 3: Pairwise comparison, biases, and statistics (2 hours)

### Pairwise, both ways round

“Which of these two answers is better?” is often easier to judge consistently than an absolute grade. But judges, like people, favour whichever answer they read first. `pairwise.py` asks **twice**, A-then-B and B-then-A, and counts a win only when both orders agree; otherwise the outcome is “inconsistent”. The inconsistency rate is your measured **position bias**. In the tests, a judge that always prefers the first answer is caught completely: 100% inconsistent.

Swapping does *not* fix **verbosity bias**. A judge that prefers the longer answer prefers it in both orders, so its mistakes look perfectly consistent. The tests prove it: such a judge picks A on Q19 both times, because A’s answer is longer, and shows almost no position bias. Defend against length with the rubric (“length is not a virtue”), with reference answers, and by checking a sample of wins by hand. Also watch for **self-preference**: a judge from the same model family as the system it grades may favour its family’s style. If you can, judge with a different model than the one that answered.

### Is B really better?

On my labels, B averages 0.922 and A 0.766 (correct = 1, partial = 0.5, incorrect = 0). That’s a gap of 0.156, which looks decisive. `stats.py` asks how much of it could be luck from *which* 32 questions you happened to write, using the **bootstrap**: resample the 32 questions with replacement 10,000 times, recompute B minus A each time, and read the middle 95%.

> B − A = +0.156, 95% interval \[−0.016, +0.328\]: **not shown to be different.**

The interval includes zero. With 32 questions, the data can’t rule out that the systems are equally good, even though B is better on every *kind* of failure you can see. Questions stay paired (the same question for A and B), which removes easy-versus-hard noise; that’s why paired designs need far fewer questions.

How many would you need? If new questions behave like these, the interval narrows with more of them:

| Questions | 95% interval for B − A | Shown? |
| --- | --- | --- |
| 32 | \[−0.016, +0.328\] | no |
| 64 | \[+0.039, +0.281\] | yes |
| 96 | \[+0.057, +0.255\] | yes |
| 128 | \[+0.070, +0.246\] | yes |

(Computed by repeating the same 32 pairs, so treat it as a rough guide, not a promise.) The lesson for customers: small evals find *problems* well and prove *differences* badly. Grow the set before claiming a win.

### Exercise 3.1: the honest sentence

Write the one sentence you’d put in a status update about B against A, from the human-labelled results alone.

- Solution

  Something like: “System B scored higher than A on 32 hand-graded questions (0.92 against 0.77) and fixed every stale-policy and leak error we found, but 32 questions aren’t enough to rule out chance; we’re extending the set to 100 to confirm.” It says what you know, what you don’t, and what you’re doing about it. Avoid both “B is 20% better” and “no difference”.

### Exercise 3.2: a biased comparison

Run `evalkit pairwise --record` and look at the position bias line. If it’s high, what do the “inconsistent” questions have in common?

- What to look for

  Usually they’re the close calls: both answers right, one slightly more complete; or both partial in different ways. There, the judge has no strong preference and the order decides. That’s useful in itself: inconsistent pairs are where your rubric needs to say what “better” means. Decisive pairs (a correct answer against a stale one) should be consistent; if they aren’t, the judge or the prompt is broken.

## Lesson 4: Evals in CI (2 hours)

**The point:** an eval you run once is a report. An eval that runs on every change is a safety net.

### The gate

`baseline.json` holds the metrics of the version you trust, each with a **tolerance** sized to the noise. On 32 questions, one answer is about 3 points, so the check-pass-rate tolerance is 0.035: a change may cost one question, never two. `evalkit gate` fails the build if any metric falls below baseline minus tolerance, or is missing. Raising the baseline is a deliberate, reviewed edit, never automatic.

### Replay in CI, record on purpose

`.github/workflows/evals.yml` runs the unit tests, then the judge in **replay** mode (from committed cassettes, so CI needs no API key and costs nothing), then the gate. When a pull request changes the system’s answers, the judge’s requests change, the cassette has no recording, and CI fails with a clear message. The developer then records locally with their key, reviews the metric changes, and commits the new cassettes with the code. So every quality change is *seen* in review, never silently absorbed.

Online evaluation, which samples live traffic, runs the reference-free faithfulness judge on it, and watches user feedback, belongs to Week 25 (observability). The offline gate is what stops a bad change from shipping at all.

### Exercise 4.1: trace a pull request

A teammate changes the answer prompt so answers are shorter. Walk through what happens in CI, what they must do, and what a reviewer should look for.

- Solution

  Unit tests pass. `evalkit judge` in replay fails: the answers changed, so the judge requests’ hashes miss the cassette. Locally, they regenerate the answers, run `evalkit judge --record` with their key, run `evalkit gate`, and commit the code and cassettes together. The reviewer reads the judge’s diff, not just a green tick: did correctness hold while faithfulness rose (shorter answers invent less), or did “partial” grow because conditions got cut? If the change is a real improvement, the reviewer approves raising the baseline in the same pull request.

## Build: evalkit in seven stages (9 hours)

| Stage | You write | Tests | Time |
| --- | --- | --- | --- |
| 1 | TODO 1 `check`; then `evalkit checks` | `test_checks_*` | 1 hr |
| 2 | TODO 2 `judge_prompt` | `test_judge_prompt_and_request` | 1 hr |
| 3 | TODO 3 `cohen_kappa` | `test_kappa_by_hand`, `test_a_lenient_judge_*` | 1 hr |
| 4 | TODO 4 `decide` | `test_decide`, the bias tests | 1 hr |
| 5 | TODO 5 `bootstrap_diff`; then `evalkit compare` | `test_bootstrap` | 1 hr |
| 6 | TODO 6 `check_gate`; push and watch the workflow run | `test_gate`, `test_cli.py` | 1 hr |
| 7 | Live judges, pairwise, the judge-based comparison, the baseline, the README | All 14 tests | 3 hr |

**Stage 7, live** (a few cents on Haiku, more on Sonnet):

```bash
uv run evalkit judge --system A --record
uv run evalkit judge --system B --record
uv run evalkit judge --system B --model claude-sonnet-5-5 --record
uv run evalkit pairwise --record
uv run evalkit compare --source judge
```

Then add `judge_correct_rate` and `judge_faithful_rate` to `baseline.json` from your Haiku run on B, with tolerances of about 0.035, and commit the cassettes. Your README gets the agreement tables for both judges, your decision on which judge to use where, the pairwise result with its position bias, and both comparison intervals (human labels and judge labels).

### Stretch goals

1. **Grow the set.** Add 32 questions (from P2 tickets, never shown to the systems while you wrote them), with answers from your Week 15 pipeline, and label them. Does B’s advantage become significant?
2. **A second labeller.** Have a friend label 20 answers with your rubric. Compute human-to-human kappa: that’s the ceiling for any judge.
3. **A faithfulness-only judge** that needs no reference, run over your Week 15 `kb ask` outputs, ready for Week 25’s online monitoring.
4. **Few-shot judging.** Add two worked examples to the rubric (one partial, one unfaithful) and measure the kappa change.

## Customer drill and writing task (5 hours)

### Role-play: “Give me one number” (45 minutes)

**Setup:** Morgan, ShipFast’s VP of customer experience, has five minutes. “Is the new assistant better than the old one? Yes or no. I need to tell the board.”

**Your goals:**

1. Give an honest headline in one sentence (Exercise 3.1), then the two numbers that matter most to her: wrong answers and leaked internal answers, before and after.
2. Explain the uncertainty without statistics jargon (“on 32 questions we can’t rule out luck; on about 100 we’d know”).
3. Leave with a decision: what she can say to the board today, and what you’ll have in two weeks.

**To start:** message me “Start Week 16 role-play”.

### Decomposition case: “Evaluate an agent that issues refunds” (45 minutes, timed)

ShipFast wants an agent that reads a claim, checks the shipment, and proposes a refund amount for a person to approve. Design the evaluation: what’s checked deterministically, what needs a judge, what needs people, the golden set, the safety metrics (wrong amounts, refunds that should have been refused), and the CI gate. Then message me “Review my Week 16 case”.

### Writing: an evaluation plan (2 hours)

One page for ShipFast’s assistant: the metrics and why each matters, how the golden set grows, how the judge is validated and re-validated, the CI gate and its tolerances, and what’s monitored after launch (preview of Week 25).

## Done when

- [ ] Exercises 1.1 to 4.1 attempted, each before opening its solution
- [ ] All 14 tests pass, and the workflow runs green on GitHub
- [ ] Both judges recorded, with kappa for correctness and faithfulness
- [ ] Pairwise run with position bias reported
- [ ] Baseline includes judge metrics; the gate passes in replay
- [ ] README, role-play, case and plan done

**Next week:** Week 17, MCP I. You’ll expose ShipFast’s data and actions through the Model Context Protocol, so any MCP client (Claude among them) can use them as tools.
