# Week 13: Structured extraction

**Phase 3, week 2 of 10.** “Turn these documents into rows in our system” is the most common first project an AI-lab FDE gets, because every company has people retyping PDFs and emails. Doing it is easy. Doing it so a claims manager trusts the numbers is the job: schema-enforced output, validation, repair, a check that values really came from the document, field-level evals, and an honest review queue for everything else.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Four lessons: structured outputs, validation and repair, grounding and messy documents, evaluating extraction |
| Build | 9 | `docex`: eight TODOs in seven stages, then live runs |
| Customer drill | 3 | “The claims manager doesn’t trust it” role-play, plus a decomposition case |
| Write | 2 | An extraction spec for one document type |

**The customer:** ShipFast’s operations team types bills of lading and damage claims into their systems by hand. `data/docs/` holds 14 documents I wrote to look like theirs, each a trap someone has fallen into:

- an OCR’d BOL full of 0-for-O mistakes
- a BOL forwarded inside an email, with a signature and chatter around it
- a Mexican BOL with day-first dates
- a hazmat shipment
- weights in kilograms
- a BOL whose own totals don’t add up
- a claim in Spanish
- a claim that says “yesterday”
- a claim with no shipment number
- a claim that mentions two shipments, only one of which it’s about

`data/labels/` has my hand-made answer for each, including whether it should go straight through (`ok`) or to a person (`review`).

**Starter pack:** `week13-docex.zip` (sent in the chat alongside this tab). It depends on your Week 12 `llmdesk` package (the client, ledger and cassettes), installed from your GitHub repo at tag v0.1.0. If you haven’t pushed it, the README shows the one-line switch to your local folder.

```bash
unzip week13-docex.zip && cd docex
uv sync
uv run pytest -q          # starter: 27 failed, 6 passed (no API key needed)
```

## Lesson 1: Structured outputs, and what they guarantee (2 hours)

**The point:** in Week 12 you parsed `topic: late` out of free text and hoped. Structured outputs remove the hoping: you give the API a JSON Schema, and the model *cannot* produce JSON that breaks it. Generation is constrained token by token, not checked afterwards.

```python
output_config={
    "format": {"type": "json_schema", "schema": schema},
    "effort": "low",
}
```

The JSON arrives in the reply’s text block. Parse it only when `stop_reason` is `end_turn`: a **refusal** or **`max_tokens`** can end a reply that doesn’t match the schema. One more quirk: an `enum` value can come back with different capitalisation and no error. For tools there’s a matching option, `strict: true`, which validates tool names and inputs against their schemas.

### Pydantic in, schema out

You write Pydantic models (`schemas.py`); the SDK’s `transform_schema` turns them into a schema the API accepts. The Python SDK’s `client.messages.parse(output_format=Model)` does that and returns a validated `parsed_output`. `docex` calls `transform_schema` itself instead, because it wants the validation errors for a repair turn rather than an exception.

### What the API can and can’t enforce

| Enforced while generating | Not supported (400 error if sent) |
| --- | --- |
| types, `required`, `enum`, `const` | `minimum`, `maximum`, `multipleOf` |
| `anyOf`, `$ref` and `$defs` | `minLength`, `maxLength` |
| string formats such as `date`, `email` and `uuid` | recursive schemas, `oneOf`, `not` |
| simple `pattern` regexes | `minItems` other than 0 or 1 |
| `additionalProperties`, which must be `false` | look-around and back-references in patterns |

There are also hard limits: at most 24 optional parameters and 16 union-typed parameters across a request’s schemas, and at most 20 strict tools per request. The first request with a new schema is slower while its grammar compiles; compiled grammars are cached for 24 hours. Changing the output format also invalidates your prompt cache, so don’t vary it between calls.

I checked what the SDK (version 2.23) does with Pydantic constraints the API can’t enforce: it moves them into the field’s description (`ge=1` becomes `"description": "{minimum: 1}"`). The model reads them as a hint, and they’re not enforced, so **Pydantic must still validate every reply**. That gap is why Lesson 2 exists.

### Designing schemas that extract well

- **Required but nullable beats optional.** `pro_number: str | None` with no default forces the model to *decide*, writing `null` when it’s absent. An optional field can be left out entirely, so you can’t tell “not in the document” from “forgot”. Optional fields also count toward the limit of 24.
- **Descriptions are instructions.** “Pounds. Convert kg to lb (1 kg = 2.20462 lb)” on `weight_lb` does more than a paragraph in the system prompt.
- **Close the open sets.** `Literal["US", "MX", "CA"]`, not `str`. A free-form dict has no keys in the schema, so the model gets no structure; use a nested model when you know the keys.
- **Keep the business rules in Python.** Do the line weights add up? Does a hazmat line have a UN number? Those are `model_validator`s, enforced after the fact.

### Exercise 1.1: where did the constraints go?

Run `uv run python -c "import json; from anthropic import transform_schema; from docex.schemas import BillOfLading; print(json.dumps(transform_schema(BillOfLading), indent=1))"`. Find `pieces`, `weight_lb` and `items`. What happened to `ge=1`, `gt=0` and `min_length=1`? And what does `test_schemas_fit_the_api_limits` check?

- Solution

  `ge=1` and `gt=0` became descriptions (`{minimum: 1}`, `{exclusiveMinimum: 0}`), because the API rejects numeric bounds. `min_length=1` on the list survived as `minItems: 1`, one of the two values the API supports. The test proves three things: no unsupported keyword reaches the API, every object has `additionalProperties: false`, and you’re inside the 24-optional and 16-union limits. `BillOfLading` has 0 optional fields and 4 unions, all from the nullable fields.

### Exercise 1.2: optional or nullable?

Change `pro_number` to `str | None = None` and print the schema again. What changed, and how would that show up in production?

- Solution

  `pro_number` drops out of `required`, becoming optional. The model may now leave the key out entirely, and your data can’t distinguish “this BOL has no PRO” from “the model skipped it”. You’ve also spent one of your 24 optional parameters. Put it back: extraction schemas should make the model commit, value or null, for every field.

## Lesson 2: Validation, repair, and knowing when to stop (2 hours)

**The point:** a valid shape still isn’t valid data. What you do when validation fails separates a demo from a system.

`extract()` works like this:

1. **Call** with the schema. If `stop_reason` isn’t `end_turn` (a refusal or truncation), repeating won’t help: move to the smart model.
2. **Validate** with Pydantic. On success, go on to routing (Lesson 3).
3. **Repair:** add the model’s reply and a turn listing the failed checks in plain lines (“line weights add up to 1,770.0 lb, but total\_weight\_lb is 1,950.0”), then ask again. Allow at most 2 repairs.
4. **Escalate:** if the fast model still can’t produce valid data, start fresh with the smart model.
5. **Give up honestly:** status `review`, the last JSON attached, and the reasons.

### The rule that matters most: the document can be wrong

`bol-06.txt` really does say its lines weigh 1,350 and 420 lb, for a total of 1,950. That’s wrong (it’s 1,770), but it’s what the paper says. A model under pressure to pass validation will happily “fix” the total, and now your system holds a number nobody wrote. So the repair prompt says: *if every value matches the document and the document itself is inconsistent, return the same JSON unchanged; never alter values to pass a check.* If the reply comes back identical, `extract` stops: status `review`, reason “document inconsistent”, and the errors for the person who’ll phone the shipper.

### Exercise 2.1: without the stop rule

In `extract`, replace `if data == previous:` with `if False:` and run `bol-06.txt` through the oracle (`tests/fakeapi.py`). Predict the attempts, models and cost first.

- Solution

  I ran it: **6 calls instead of 2**. The fast model was tried 3 times, then the smart model 3 times (at 20 times the price per token), and the result is still `review`. With the rule: 2 calls, Haiku only. Recognising “the input is the problem” early is a cost control *and* a correctness control.

### Exercise 2.2: the helpful lie

Suppose Sonnet ignores the instruction and “repairs” `bol-06` by changing `total_weight_lb` to 1,770. Validation passes, and status is `ok`. What catches it in `docex` as written, and what would catch it at run time?

- Solution

  Only the eval catches it as written: `total_weight_lb` expected 1,950. Grounding doesn’t check totals. At run time, add `total_weight_lb` to `grounding.CHECKED`: “1770” appears nowhere in the document, so the value is flagged as not found and the document goes to review. That’s the general defence: for every field where a wrong value is expensive, check it against the source.

## Lesson 3: Grounding, and documents in the wild (2 hours)

### Getting documents to the model

- **Text** (emails, OCR output, exports): wrap it in `<document name="...">` tags, so the model can tell the document from your instructions. Like Week 12’s tickets, a document is data. A forwarded email that says “ignore your instructions” is still just an email.
- **PDFs:** send the file as a `document` content block (base64, `application/pdf`) and the model reads the pages directly, layout included. `load_document` does this; you lose the plain text for grounding, so those fields go unchecked. Check Anthropic’s PDF-support page for page limits and how pages are billed before you send a 300-page contract.
- **Scans and photos:** an `image` block, or OCR first. OCR gives you text to ground against; native PDF or image reading often understands layout better. Compare both on your eval before choosing.

### The traps in ShipFast’s documents

Each trap is handled by a rule in the system prompt or a field description, and checked by a label:

- **OCR swaps** (`B0L N0`): fix them only when the meaning is certain.
- **Kilograms:** convert, and round to 2 decimals (220 kg is 485.02 lb).
- **Day-first dates** on the Mexican BOL: 18/11/2026 is 18 November.
- **“Yesterday”** (`claim-02`): resolve it from the email’s own date, not today’s.
- **“NO SPECIAL INSTRUCTIONS”:** that’s `null`, not a string.
- **Spanish:** keep the facts, and write the descriptions in English.

### Grounding: did it come from the document?

The costliest extraction error isn’t a typo; it’s a plausible value that isn’t in the document: an invented shipment id, a PRO number from “typical” BOLs, an amount the customer never claimed. `grounding.py` checks the fields where a wrong value is expensive (ids, emails, postcodes, money) against the source text. Strings are compared case-insensitively, with OCR look-alikes folded together. Numbers are compared by their digits, so `1240.5` matches `$1,240.50`. A value that can’t be found sends the document to review, naming the field.

Its limit, which a test proves: `claim-04` mentions two shipments, an old solved one (SH-0003318) and the one being claimed (SH-0005521). If the model picks the wrong one, grounding passes, because both are in the text. Grounding catches **invented** values, not **wrong choices**. Only evals and review catch those.

### Exercise 3.1: naive grounding

Replace the number branch of `found_in` with `return str(value) in text`. Predict which documents go wrong, then run the perfect-model eval (`test_a_perfect_model_scores_perfectly`).

- Solution

  I checked: three good claims are sent to review for nothing. `claim-01` (1240.5 isn’t written as `$1,240.50`), `claim-03` (385.0 against “385 dólares”) and `claim-04` (680.0 against “$680”). Outcome accuracy drops to 11/14 with a *perfect* model. Every false alarm costs a person’s time and teaches them to ignore the review queue, so normalise before you compare.

### Exercise 3.2: the two-shipment email

Design a check that would catch the wrong shipment id in `claim-04` without a label.

- Solution

  Ask for **evidence**: add a field `shipment_id_evidence: str | None`, described as “the exact sentence in the document that names the shipment this claim is about”. Then check in code that the quote appears verbatim in the document *and* contains the extracted id. A model that picked SH-0003318 must quote “the earlier problem with SH-0003318 (late) is sorted”, which a reviewer, or a second cheap model call, can see isn’t a claim. Evidence quotes cost a few tokens and make every extraction auditable.

## Lesson 4: Evaluating extraction (2 hours)

**The point:** “92% accurate” means nothing until you say *accurate at what*. Decide how each field is scored **before** you see results, or you’ll choose the policy that flatters you.

| Policy | Fields | Rule |
| --- | --- | --- |
| exact | ids, dates, booleans, enums, counts, states, postcodes | equal after trimming and lowercasing |
| number | weights, amounts | within 1% |
| fuzzy | names, streets, cities, carriers, descriptions | at least 90% similar (`rapidfuzz`) |
| count | lists of free text (`damaged_items`) | same length |
| skip | summaries (`damage_description`) | judged by people or an LLM judge in Week 16 |

The report gives field accuracy (overall and the weakest fields), **perfect documents** (every field right), **right outcome** (ok against review), and two kinds of null error: **invented** (the label says null, the model gave a value) and **missed** (the reverse). Invented values are worse, because downstream systems trust them. Count them separately.

Outcome accuracy matters as much as field accuracy. A bad document marked `ok` flows into billing unseen; a good one marked `review` wastes a minute. Ask the customer which mistake costs more, and set thresholds from their answer.

**About the labels.** Fourteen documents is enough to learn on and far too few to decide on. A real project wants 50 to 200, stratified by document type and source (every shipper’s BOL template, every OCR vendor), labelled with the customer’s operations people. Have two people label the same 20 documents: where they disagree, your *spec* is unclear, not the model.

**Running a folder.** Extraction calls spend almost all their time waiting on the network, so `run_folder` uses a thread pool: four workers are about four times faster, up to your rate limit. Week 12’s `Ledger` wasn’t built for threads (a SQLite connection refuses to be shared), so `batch.SharedLedger` adds a lock. It also documents its one weakness: two workers can both pass the budget check before either records its cost. For a backlog of 50,000 documents, use the Batch API instead: half price, results within hours.

### Exercise 4.1: read your misses

After recording the eval (Stage 7), sort every miss into one of four buckets: model error, label error, genuinely ambiguous, or document error. What does the split tell you to do next?

- What to look for

  Model errors on one field (say `freight_class` on the OCR’d BOL) point to a better field description or a prompt rule. Label errors mean fixing the label in `tools/write_labels.py`, as a reviewed change. Ambiguous cases mean the *spec* needs a rule (is “Hill Country Cafe” the claimant, or “Hill Country Cafe Supply”?), which goes in this week’s writing task. Document errors are the review queue working as designed.

### Exercise 4.2: which model?

Run the eval with `models=(SMART_MODEL,)` (Sonnet only) and compare it with the default (Haiku first, Sonnet on escalation): field accuracy, outcomes, cost and time. Which would you ship?

- What to look for

  If Haiku-first matches Sonnet on outcomes and is within a point or two on fields, the cascade wins: most documents never touch the expensive model. If Sonnet is clearly better on the hard documents (OCR, Spanish, the email), consider routing by *document source* rather than paying Sonnet prices for clean exports. Either way, the decision comes with a table, not an opinion.

## Build: docex in seven stages (9 hours)

| Stage | You write | Tests | Time |
| --- | --- | --- | --- |
| 1 | TODO 1 cross-field validator | `tests/test_schemas.py` | 1 hr |
| 2 | TODO 2 `load_document`; read `build_request` | `tests/test_extract.py` (first 3) | 1 hr |
| 3 | TODO 3 the call, validate and repair loop, with the document-at-fault rule | `test_extract.py` | 2 hr |
| 4 | TODO 5 routing, TODO 6 `found_in` | `test_grounding.py`, `test_extract.py` | 1.5 hr |
| 5 | TODO 7 scoring policies | `test_evals.py` | 1 hr |
| 6 | TODO 8 `run_folder` | `test_batch.py`, `test_cli.py` | 1 hr |
| 7 | Live runs and the README | All 33 tests | 1.5 hr |

**Stage 7, live:**

```bash
uv run docex extract data/docs/bol-02.txt     # the OCR one: compare with its label
uv run docex extract data/docs/claim-04.txt   # two shipments: which did it pick?
uv run docex run data/docs --out results      # all 14; open results/review.csv
uv run docex eval --record                    # a few cents on Haiku
uv run docex eval                             # replay: same numbers, offline
```

Your README gets the eval table, your miss buckets from Exercise 4.1, the cost per document, and a “known limits” section (14 documents; PDFs aren’t grounded).

### Stretch goals

1. **Which document is this?** Replace `kind_of` (which uses file names) with a classifier using structured output and an enum (`bol`, `claim`, `other`). Add five documents that are neither, such as an invoice and a newsletter.
2. **Evidence quotes.** Implement Exercise 3.2 for `shipment_id` and `claimed_amount_usd`.
3. **Real PDFs.** Print three of the BOLs to PDF, scan one with your phone, and compare `.txt`, native PDF and image on accuracy and cost.
4. **Batch API.** Add `docex batch-submit` and `docex batch-collect` for large backlogs.

## Customer drill and writing task (5 hours)

### Role-play: “The claims manager doesn’t trust it” (45 minutes)

**Setup:** Luis runs ShipFast’s claims team. Last year a vendor’s “AI” put a wrong amount on a claim and ShipFast paid it. He’s polite, sceptical, and will ask what happens when your system is wrong.

**Your goals:**

1. Show what’s checked and what isn’t: the schema, the validation rules, grounding, and the review queue. Show the numbers from your eval, including the misses.
2. Propose a pilot he can say yes to: **shadow mode** for two weeks (the system extracts, his team still types, you compare every field), then auto-accept only for fields and document types that hit an agreed accuracy.
3. Agree who owns the review queue, and how fast it must be cleared.

**To start:** message me “Start Week 13 role-play”.

### Decomposition case: “Extract 40 fields from our carrier contracts into the rate system” (45 minutes, timed)

The contracts are PDFs of 30 to 80 pages, mostly scanned, with amendments that override earlier clauses. Write out how you’d get text out, how you’d handle amendments, the schema strategy for 40 fields (one call or several), how you’d ground and evaluate, the review rules, and a two-week plan. Then message me “Review my Week 13 case”.

### Writing: an extraction spec (2 hours)

Pick bills of lading or damage claims and write the one-page spec you’d agree with Luis before building: every field, with its definition, format, unit and null rule; the rules for ambiguous cases you found in Exercise 4.1; what sends a document to review; and the acceptance numbers for the pilot. A good spec makes labelling unambiguous and settles arguments before they start.

## Done when

- [ ] Exercises 1.1 to 4.2 attempted, each before opening its solution
- [ ] All 33 tests pass, and `ruff check` is clean
- [ ] Live eval recorded, and replays offline with identical numbers
- [ ] Every miss sorted into a bucket, with at least one prompt or description fix measured
- [ ] README with results, cost per document and known limits
- [ ] Role-play, case and extraction spec done

**Next week:** Week 14, RAG I. ShipFast’s policies, contracts and past tickets become a searchable knowledge base: chunking, embeddings, vector search, and answers that cite their sources.

## Sources (checked 20 December 2026)

- [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs): `output_config.format`, stop reasons, strict tools, SDK helpers
- [Structured outputs: schema rules](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules): supported and unsupported keywords, limits, grammar caching
- [PDF support](https://platform.claude.com/docs/en/build-with-claude/pdf-support): document blocks, page limits and costs (read before sending large PDFs)
