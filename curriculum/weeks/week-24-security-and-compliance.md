# Week 24 — Security and compliance

**Phase 4 · Week 24 of 30 · about 13 hours**

Every enterprise deal reaches the same gate: a security review. A questionnaire with dozens of questions arrives, a reviewer asks for your threat model, and somebody asks whether you are SOC 2 compliant and whether you will sign a BAA. FDEs are often the person who answers, because they know how the system actually works. Answers that are vague, or claims nobody can show, are what delay go-live.

This week you build **trustkit**: the controls a reviewer asks about for P3, written so that tests prove them. Then you use it to produce the Week 24 deliverable from the curriculum: **a threat model and a security questionnaire answered for P3**, with evidence behind every claim.

**By the end of the week you can:**

- threat-model an LLM application with STRIDE and the OWASP Top 10 for LLM Applications (2026 edition)
- keep personal data away from the model with pseudonymisation, and give it back only to humans
- keep secrets out of code, bundles and logs, and prove it in CI
- keep an audit log that shows tampering
- explain data residency for Claude on Bedrock, and what SOC 2 and HIPAA ask of you
- answer a security questionnaire honestly, with evidence

**Starter pack:** `week24-trustkit.zip` (sent in our chat). The starter shows **17 failed, 4 passed**.

---

## Lesson 1 — Threat-modelling an LLM application

A threat model answers four questions: what are we building, what can go wrong, what are we doing about it, and did we do a good job? For P3, start from the data flow (`security/data-flow.md`): ticket in, personal data pseudonymised, facts looked up, Claude called through Bedrock, action decided in code, draft revealed to a person, everything audited. Draw the **trust boundaries**: the customer’s ticket text (untrusted), tool results (untrusted data), the model (follows instructions it should not), your code, the person who approves.

Then go through each component with **STRIDE**: spoofing, tampering, repudiation, information disclosure, denial of service, elevation of privilege. For the parts that are specific to LLMs, use the **OWASP Top 10 for LLM Applications**. The current edition, published in August 2026, is:

|  |  |  |  |
| --- | --- | --- | --- |
| LLM01 Prompt Injection | LLM02 Sensitive Information Disclosure | LLM03 Excessive Agency | LLM04 Supply Chain |
| LLM05 Data and Model Poisoning | LLM06 Unbounded Consumption | LLM07 Misinformation | LLM08 Hidden Context Exposure |
| LLM09 Vector and Embedding Weaknesses | LLM10 Improper Output Handling |  |  |

The 2025 edition you may have seen ranked these differently and had other names for some (System Prompt Leakage, for example). Name the edition when you cite an entry.

### A threat model that cannot rot

Most threat models are written once, for a review, and are out of date a month later. `security/threats.yaml` keeps P3’s as data: each threat has a component, a STRIDE category, an OWASP entry where one applies, likelihood and impact from 1 to 5, a status, and controls. Every control points at **evidence**: a test in the repository (`tests/test_pii.py::test_the_model_never_sees_the_values`) or a document. `threats.check()` fails the build when evidence disappears, when a “mitigated” threat has no test behind it, or when an “accepted” risk has nobody named as accepting it.

A mistake I made writing the example: my first draft of T01 (prompt injection) cited the threat-model test itself as evidence, which proves nothing. The real controls for T01 are P3’s tests, in another repository, so T01 is now `partly_mitigated` until you bring that evidence over (Exercise 1.2).

### Exercise 1.1 — TODO 6

Implement `threats.check()`. Tests: `test_threats.py`.

### Exercise 1.2 — Finish P3’s threat model

The shipped model has 7 threats and covers five OWASP entries. `trustkit threats` lists the five it does not mention: LLM03, LLM05, LLM08, LLM09 and LLM10. Extend the model to at least 20 threats across every component (the help-desk feed, the MCP server, retrieval, the model calls, the approval step, the deployment, the people), with every OWASP entry either addressed or marked not applicable with a reason. Bring P3’s injection tests in as evidence for T01.

- Hint

  LLM03 (Excessive Agency) is where P3’s design is strongest: code decides amounts, and the agent has no write tools. LLM08 (Hidden Context Exposure) covers the prompts and instructions a user should not be able to extract. LLM09 covers your retriever, including the permission filters from Week 15.

---

## Lesson 2 — Personal data: minimise, pseudonymise, reveal only to people

The best personal data to protect is data you never sent. Masking (`[email]`, as P3 does in replies) loses information: the model cannot write “we will call you on the number you gave”. **Pseudonymising** keeps it usable: each value becomes a stable token (`<EMAIL_1>`, `<PHONE_1>`), the mapping stays in the worker’s memory for that ticket, the model works with tokens, and `reveal()` puts the real values back into the draft for the human reviewer.

Detectors must check what they find. On the test ticket, `find()` flagged the email, both copies of the phone number, the card number and the SSN, and left the order reference `1234-5678-9012-3456` alone: it looks like a card number but fails the **Luhn** checksum. SSN-shaped numbers count only if their parts are ones the Social Security Administration issues (never area 000, 666 or 900–999, group 00 or serial 0000). Each false positive is a token where the reply needed the value; each false negative is a leak.

Tokens are numbered per ticket, and the HMAC key keeps them from being guessed: `<EMAIL_1>` in one ticket says nothing about `<EMAIL_1>` in another.

### Exercise 2.1 — TODO 1 and TODO 2, then P3

Implement `luhn_ok()` and `Pseudonymizer.token()`. Then wire the pseudonymiser into P3: `hide()` before both model calls, `reveal()` on the draft for the reviewer, and a test that the fake API never receives an email, phone, card or SSN from any golden-set ticket.

- Hint

  Regex detectors miss names and street addresses. For those, a named-entity model (spaCy, or Microsoft Presidio, which combines both approaches) is the usual next step. Measure its false positives on your golden set before you trust it.

---

## Lesson 3 — Secrets: out of code, out of bundles, out of logs

Two tools, both meant to run in CI:

- `scan_tree()` looks for Anthropic keys, AWS keys, private keys, JWTs and GitHub tokens in every text file, skipping tool folders and binaries. A line can carry `trustkit: allow` for a deliberate fake.
- `ScrubFilter` is a logging filter: it formats each record, scrubs secrets and personal data from the message and the traceback, and passes it on. Attach it to every handler, and a debug line that prints a request never becomes an incident.

The scanner’s first catch was my own: a test that writes a fake private key to a temporary file contained the key header as a literal, and `test_this_repository_has_no_secrets` failed. The fix was the allow marker, which is also the reviewable record that the fake is deliberate. I then ran it over P3, shipfast-mcp and airgap-kit: no findings. (Wheels in a bundle are zip files, which the scanner skips as binary; scanning inside them is Exercise 3.2.)

Where secrets live instead: AWS Secrets Manager, reached through the VPC endpoint you built in Week 23, read by the app’s role at start-up; never in images, bundles, Terraform state you share, or environment files in the repository.

### Exercise 3.1 — TODO 3 and TODO 4

Implement `ScrubFilter.filter()` and `scan_tree()`. Then add `trustkit scan` as a CI step in P3 and in airgap-kit.

### Exercise 3.2 — Scan the bundle

Extend the scanner to look inside `.whl` and `.tar.gz` files (they are zip and tar archives), and make `airgap build` refuse to finish when it finds a secret.

---

## Lesson 4 — An audit log that shows tampering

When something goes wrong, the audit log is how you show who approved what. An ordinary log file can be edited by anyone with write access. `AuditChain` makes edits visible: each entry carries an HMAC over its own content and the previous entry’s MAC, so changing, deleting, inserting or reordering any line breaks verification at that line. `test_every_kind_of_tampering_is_caught` does all four.

It also shows the chain’s limit: if the newest lines are cut off, what remains is still a valid chain. The fix is to publish the latest MAC (the **head**) somewhere the app cannot rewrite, every hour or so (CloudWatch Logs, or an S3 bucket with Object Lock), and verify against it. And without the key, nobody can forge a valid chain: rebuilding the same entries under another key fails on every line.

The key is a secret like any other (Secrets Manager), and it should be different from anything the app uses for other purposes.

### Exercise 4.1 — TODO 5, then P3

Implement `verify()`, including the `expected_head` check. Then record every P3 approval and decision in an audit chain, and publish the head with a scheduled task.

---

## Lesson 5 — Data residency

“Where is our data processed?” is often the first question a European or public-sector customer asks. For Claude on Bedrock, the answer depends on the model id you send. Inference profiles carry a prefix that tells AWS where it may route the request: a geographic prefix (`us.`, `eu.`, `jp.`, `au.`) keeps it within that geography, while `global.` lets AWS route it to any supported region. Anthropic’s Bedrock documentation notes that geographic profiles cost more than `global.` for recent models. So residency is a configuration choice with a price, and it belongs in your answers to Q04 and in the architecture page.

Write down, for P3: where tickets are stored (P3 stores none after triage), where the audit chain lives, where the model runs (your inference profile), and where logs go. Every one of these is a region you can name.

---

## Lesson 6 — SOC 2 and HIPAA, for an FDE

You do not need to be an auditor, but you need to know what the words mean.

- **SOC 2** is an audit report against the AICPA’s Trust Services Criteria (security, plus optionally availability, processing integrity, confidentiality and privacy). A **Type I** report says controls were designed properly at one point in time; a **Type II** report says they operated over a period, usually 6–12 months. Customers ask for Type II. A startup without one answers by showing the controls and their evidence, which is what trustkit and your tests are for.
- **HIPAA** applies when a system handles protected health information (PHI) for a covered entity. A vendor that handles PHI signs a **Business Associate Agreement (BAA)**, and every subprocessor that touches PHI needs one too: check whether your model provider and cloud services offer a BAA, and which services it covers, before you promise anything. HIPAA’s “minimum necessary” rule is the legal version of Lesson 2.

How your work maps onto what auditors look for:

| Control area | Your evidence |
| --- | --- |
| Access control and least privilege | Week 18 scopes and per-user access; Week 23 roles, ExternalId, boundaries |
| Change management | prompt versions locked by hash (Week 21); CI gates (Week 16); reproducible bundles (Week 22) |
| Logging and monitoring | audit chain with published head; scrubbed logs; Week 25 dashboards |
| Data protection | pseudonymisation; encryption at rest and in transit; residency choice |
| Vendor management | the subprocessor list (Q24) with each one’s terms |
| Incident response | the runbook and drills of Week 26 |

---

## Lesson 7 — Answering the questionnaire

`security/questionnaire.yaml` holds 24 questions of the kind customers send, about data, access, AI-specific risks, operations and compliance. `trustkit questions` checks your answers like code: no blanks, no “TBD”, no answer over 120 words, no “yes” without evidence, and evidence that exists.

Rules that keep you out of trouble:

- **Answer for this deployment**, not for the company’s best case.
- **Never claim what you cannot show.** “No, but here is what we do instead” is a good answer. A “yes” that the customer later finds is false ends the relationship.
- **Cite providers’ own terms** for anything about them (training on data, retention, regions, BAAs), with the URL and the date you read it. Do not paraphrase from memory.
- **Point at tests.** “Personal data is pseudonymised before every model call (test: tests/test\_pii.py::test\_the\_model\_never\_sees\_the\_values)” ends the follow-up questions.

### Exercise 7.1 — Answer all 24

Answer every question for your Week 23 deployment of P3, with evidence, until `trustkit questions` passes.

---

## Build — in stages

| Stage | You do | Done when |
| --- | --- | --- |
| 1 | Unzip, `uv sync`, run the tests; read `security/` | 17 failed, 4 passed |
| 2 | TODO 1–2: PII | `test_pii.py` passes |
| 3 | TODO 3–4: secrets | `test_scrub.py` passes, including the scan of this repository |
| 4 | TODO 5–6: audit chain and threat-model check | all 21 tests pass |
| 5 | Wire the pseudonymiser, the scrub filter and the audit chain into P3, with tests | P3’s tests pass; no golden-set PII reaches the fake API |
| 6 | `trustkit scan` in CI for P3, airgap-kit and custcloud | CI green everywhere |
| 7 | Extend the threat model to 20+ threats, every OWASP entry addressed or marked not applicable | `trustkit threats` passes |
| 8 | Answer the 24 questions with evidence | `trustkit questions` passes |
| 9 | Push as `trustkit`, tag `v0.1.0` | CI green |

---

## Role-play — the security review call

Message me **“Start Week 24 role-play”**. I play Dr. Anita Shah, CISO of a regional hospital network that wants P3-style triage for its patient-transport requests (Week 22’s prospect). She has read your questionnaire answers and threat model, and has 45 minutes.

Your goals:

- walk through the threat model’s top five risks and show the evidence for each
- answer her questions about PHI, the BAA chain and data residency without overclaiming
- handle at least one question where the honest answer is “we don’t do that yet”
- leave with her list of conditions for a pilot, and a date for the next review

---

## Decomposition case — the leaked transcript

A support-assistant vendor discovers that, for three weeks, its debug logging wrote full prompts and model replies (including customers’ names, phone numbers and two card numbers) to a log group that 40 engineers could read and that is kept for a year. A customer’s auditor found it, not the vendor.

Write a one-page incident write-up:

1. What failed, at each layer (code, configuration, review, monitoring)?
2. What the vendor must do in the first 24 hours, the first week and the first month, including whom to notify (think about contracts, card-network rules and privacy law, and say what you would check rather than guessing).
3. Which of this week’s controls would have prevented it, and which would only have detected it sooner?
4. What evidence would convince the customer’s auditor it cannot happen again?

Message me **“Review my Week 24 case”** with your answer.

---

## Writing task — the security overview

Write P3’s two-page security overview for prospects: architecture and trust boundaries (one diagram), data handling and residency, identity and access, the AI-specific risks and how each is controlled, logging and audit, the software supply chain, incident response, and what certifications you do and do not have. Every claim links to a test, a file or a provider’s published terms. It replaces a dozen questionnaire answers, so keep it current.

---

## Done when

- [ ] All 21 tests pass, ruff is clean, CI is green, `v0.1.0` tagged
- [ ] P3 pseudonymises personal data before every model call, scrubs its logs, and audits every decision, with tests
- [ ] `trustkit scan` runs in CI for every repository
- [ ] P3’s threat model has 20+ threats, covers every OWASP LLM entry, and passes `trustkit threats`
- [ ] All 24 questionnaire answers have evidence and pass `trustkit questions`
- [ ] You can explain, without notes, SOC 2 Type I versus Type II, what a BAA is, and how Bedrock inference profiles affect residency
- [ ] Role-play done, case reviewed, security overview written

**Next week:** observability and reliability: OpenTelemetry traces from ticket to approved action, SLOs, cost dashboards, canary releases and rollback.
