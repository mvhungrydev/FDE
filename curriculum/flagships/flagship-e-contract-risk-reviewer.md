# Flagship E — Contract Risk Reviewer

**Domain:** legal operations · **Headline skill:** extraction with exact citations and human review · **About 65 hours** · **Start after:** Phase 3

## The customer and the problem

A freight company’s two-person legal team reviews about 40 vendor contracts a month against a written playbook: which governing law they accept, how low a liability cap can go, how much notice they need before a contract renews itself. Most of the time goes on finding the clauses, not judging them. They want an assistant that finds the key clauses, compares each with the playbook, and proposes redlines, **with every finding pointing at the exact words in the contract**, and with a lawyer accepting or rejecting every one.

Two things make this a strong FDE project: citations that can be checked mechanically, and a workflow where the software never makes the decision. The app says so plainly: **it assists reviewers and is not legal advice.**

**Starter pack:** `flagship-e-redline.zip` (sent in our chat). Five TODOs; the starter shows **22 failed**. It uses two invented contracts and a sample model output; Milestone 1 brings in CUAD.

---

## Milestones

| # | Milestone | Hours | You can show |
| --- | --- | --- | --- |
| 1 | **CUAD.** Download CUAD v1 from The Atticus Project (510 commercial contracts with over 13,000 expert labels across 41 clause categories, licensed CC BY 4.0). Load the SQuAD-style JSON into a table of (contract, category, answer text, start offset). Pick 8–10 categories your playbook will cover. | 8 | label counts per category |
| 2 | **Citations.** TODO 1, then `cite()`: Pydantic validation, then location. Measure how many of Claude’s quotes are found exactly, found after normalising, and not found. | 8 | a citation report |
| 3 | **Playbook.** TODO 2. Write the playbook as a lawyer would, with preferred, acceptable and unacceptable positions and fallback wording for each category. | 8 | the playbook reviewed in the role-play |
| 4 | **Review workflow.** TODOs 3–4, then a UI: the contract on the left with findings highlighted at their exact spans, decisions on the right, and the redline exported as a Word document with tracked changes (python-docx, or the docx skill you already have). | 16 | a contract reviewed end to end |
| 5 | **Evals.** TODO 5 on 100 CUAD contracts the prompts were never tuned on. Report precision and recall per category, and the citation failure rate. | 10 | the eval report |
| 6 | **Ship it** and record a 5-minute demo. | 15 | a URL and the video |

---

## Lesson 1 — A citation is a check, not a promise

Asking a model to “quote the clause” is not enough: models paraphrase, merge sentences, and occasionally invent a clause that sounds exactly right. `locate()` turns a citation into something code can verify. It tries an exact match first, then forgives only the differences that copying introduces: line breaks and runs of spaces become one space, curly quotes and dashes become straight ones. Then it maps the match back to offsets in the **original** text, so the highlight lands on the contract’s own words.

Everything else is rejected. The sample model output contains “Customer shall have unlimited liability for unpaid fees”, which sounds like the contract but is not in it; `cite()` rejects it before any lawyer sees it. A rejected finding is not lost: it shows up in the citation report, because a model that often fails to quote is a model that needs a better prompt.

Pydantic does the other half: the clause type must be one of the categories you support, so an “Indemnity” finding from a model asked about five categories is rejected with the reason.

## Lesson 2 — The playbook as code

A legal playbook has a small number of rule shapes, and the starter has four:

- **a list of states** (governing law): preferred, acceptable, anything else unacceptable
- **at least N** (liability cap in months of fees): higher is better
- **at most N** (notice period before automatic renewal, in days): lower is better
- **never** (non-compete, uncapped liability): presence alone is unacceptable

When the value is missing or unreadable (“the fees paid” with no number), the answer is **needs review**, never a guess. Every non-preferred position carries the playbook’s fallback wording, which becomes the proposed redline.

## Lesson 3 — The lawyer decides

`ReviewLog` is where the software hands over. Every finding needs a decision by a named reviewer: accept (use the playbook’s fallback), reject (with a reason, because “the CFO agreed 6 months” is information the next review needs), or edit (with the reviewer’s own wording). A second decision on the same finding must be an explicit revision, and the first is kept. `edits()` turns the final decisions into the redline, and `render()` marks it up, refusing overlapping edits rather than silently mangling the contract.

## Lesson 4 — Measuring against experts

CUAD’s labels are spans chosen by trained annotators. `score()` counts a prediction as correct when it has the same category and overlaps a labelled span by at least half of the shorter of the two, with each label matched at most once. Report precision and recall separately for each category: a reviewer cares far more about missing an uncapped liability clause (recall) than about one extra highlight (precision), and an average hides exactly that.

---

## Ship it

- **AWS:** contracts uploaded to S3 (encrypted, with a short retention rule) trigger a Lambda that extracts and cites; findings and decisions in Postgres on RDS; Bedrock for the model, so contracts never leave the account. Reuse Week 24’s PII scrubbing for logs.
- **Self-hosted:** `docker compose` with Postgres, the API, the UI and Ollama. Legal teams are a classic case for a self-hosted model: score it on the same 100 contracts and publish both.

---

## Role-play — the general counsel

Say **“Start Flagship E role-play”**. I play the company’s general counsel and the legal-ops manager. Expect: “If it misses an uncapped liability clause and we sign, whose fault is that?” “Our playbook isn’t written down; it’s in my head. Now what?” “Where do our contracts go?” “Can it negotiate with the vendor for us?” (no)

## Decomposition case — the missed clause

A signed contract turns out to contain an auto-renewal with 120 days’ notice. The reviewer used the assistant, and it did not flag the clause. Work out every way that could have happened (extraction missed it, the quote failed to cite, the value was unreadable and became needs review, the reviewer accepted it, the clause was in an exhibit the upload never included), how your logs would tell you which, and what you change. Say **“Review my Flagship E case”** and paste it.

## Writing task — the scope-of-use page

Write the page every user sees before their first review: what the assistant does, what it does not do, which clause categories it covers, how accurate it was on the last evaluation (per category, from your eval report), and the reviewer’s responsibilities. Have a non-lawyer friend read it and tell you what they think the tool does.

---

## Done when

- [ ] Starter TODOs 1–5 pass: **22 passed**; `redline eval` shows the sample scores
- [ ] CUAD loaded; 8–10 categories in a reviewed playbook with fallback wording
- [ ] A citation report: exact, normalised and not-found rates for Claude’s quotes
- [ ] A review UI with exact highlights, decisions logged, and a tracked-changes Word export
- [ ] Precision and recall per category on 100 held-out CUAD contracts
- [ ] Deployed on AWS and self-hosted, with the not-legal-advice notice on every screen
- [ ] Role-play, case and scope-of-use page done; a 5-minute demo recorded

*What I checked:* the 22 tests pass with the solutions, the starter shows 22 failed, a fresh install with the solutions copied in passes, ruff is clean, and `redline review` and `redline eval` give the results the tests expect. CUAD’s size, categories and licence were checked on its Zenodo and Hugging Face pages; the dataset itself was not downloaded here, and Claude was not called.
