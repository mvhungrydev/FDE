# Week 14: RAG I, foundations

**Phase 3, week 3 of 10.** Retrieval-augmented generation (RAG) means finding the passages that answer a question, then having the model answer *from those passages*, citing them. It’s how you give a model knowledge it was never trained on, keep it current without retraining, and make every answer checkable. Nearly every AI-lab FDE engagement has a RAG component. This week you build one layer at a time, so that next week, when it misbehaves, you know which layer to open.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Four lessons: chunking, embeddings and vector search, answers with citations, evaluating RAG |
| Build | 9 | `kb`: eight TODOs in seven stages, then live runs with Voyage and Claude |
| Customer drill | 3 | “Why did the bot say 30 days?” role-play, plus a decomposition case |
| Write | 2 | A one-page RAG design note |

**The customer:** ShipFast’s support agents and operations staff answer policy questions all day, from documents scattered across a wiki. The knowledge base in `kb/` has 16 documents I wrote:

- seven policies (claims, late credits, address changes, pickups, billing, hazmat, plus the **superseded 2025 claims policy**, still sitting in the folder as old policies always are)
- four carrier guides, **two of them internal-only** (what ShipFast pays its partners)
- four procedures, **three internal**, and a customer FAQ

Every document has front matter: id, title, audience, effective date, and what it supersedes. `data/questions.jsonl` holds 32 labelled questions in five kinds: **lookup** (worded like the documents), **paraphrase** (worded like customers), **multi** (needs two sections), **stale** (the old policy also matches) and **unanswerable** (the right answer is “I don’t know”).

**Starter pack:** `week14-kb.zip` (sent in the chat alongside this tab). It depends on your Week 12 `llmdesk`, like Week 13.

```bash
unzip week14-kb.zip && cd kb
uv sync
uv run pytest -q          # starter: 11 failed, 7 errors, 4 passed (no API keys needed)
```

For live runs you need `ANTHROPIC_API_KEY` and a **Voyage AI** key (`VOYAGE_API_KEY`). Anthropic doesn’t sell embeddings and recommends Voyage, whose current models include 200 million free tokens. That’s far more than this course will use, so the embedding side of this week costs you nothing.

## Lesson 1: Chunking (2 hours)

**The point:** you retrieve, cite and pay for *chunks*, not documents. If a chunk is too big, the sentence that answers the question is buried among others, and every answer costs more tokens. If it’s too small, “9 calendar days” loses the words “damage claim” that made it findable.

`ingest.py` does three things, each for a reason:

1. **Split by section first.** Authors already grouped related sentences under headings, so respect that.
2. **Pack whole paragraphs** up to a size limit (150 words by default). A table or list counts as one paragraph, so the late-delivery credit table is never cut in half. A paragraph longer than the limit is cut into **overlapping windows**, so a sentence near the cut appears in both.
3. **Give every chunk a header:** `Damage and loss claims policy (2026) > Deadlines`. It’s embedded with the text, so a bare “within 9 calendar days” carries its context.

Chunk ids are stable and readable (`claims-2026#deadlines`), and the eval labels are **by section, not by chunk**, so you can change the chunker without relabelling anything.

### What the settings did (my measurements, lexical baseline, k=5)

| Setting | Chunks | hit@5 | MRR |
| --- | --- | --- | --- |
| 25-word chunks | 100 | 89.7% | 0.685 |
| 40-word chunks | 68 | 96.6% | 0.734 |
| 150-word chunks (default) | 59 | 93.1% | 0.699 |
| 400-word chunks | 59 | 93.1% | 0.699 |
| 150 words, **no header** | 59 | 86.2% | 0.616 |

Two lessons follow. First, ShipFast’s sections are short, so above about 75 words the limit changes nothing; on real 20-page contracts it matters a lot. Second, the header is worth more than any size tweak. Smaller chunks scored a little higher here, but they also hand the model less context per hit. Measure on your own documents and questions; never copy someone else’s chunk size.

### Exercise 1.1: predict, then measure

Before running it, predict whether 25-word chunks will help or hurt the *paraphrase* questions, and why. Then change `MAX_WORDS` and run `kb eval-retrieval --embedder hash`.

- Solution

  They hurt. Hit@5 on paraphrases fell from 0.89 to 0.78 in my run. Tiny chunks split rules from the sentences that give them meaning, and the header can’t carry all of it. Customers’ words match a section’s *topic* more than its exact sentences, and topics need some text around them.

### Exercise 1.2: why label by section?

What would break if `questions.jsonl` labelled relevant *chunk ids* instead of (document, section) pairs?

- Solution

  Every change to the chunker (size, overlap, splitting rules) renames chunks (`#deadlines` becomes `#deadlines-2`), so the labels silently stop matching and the eval reports nonsense. Section-level labels say what a human means (“the answer is in the Deadlines section of the 2026 claims policy”), which stays true whatever you do to the chunker.

## Lesson 2: Embeddings and vector search (2 hours)

**The point:** an embedding model turns text into a vector so that texts with similar *meaning* get nearby vectors: “broken items after the driver left” lands near “concealed damage must be reported within 5 days” with no words in common. Search becomes: embed the question, then find the nearest chunk vectors.

### Three embedders, one interface

- **`VoyageEmbedder`:** a real semantic model. The current family is voyage-4 (plus large and lite versions): 32,000-token context, 1,024 dimensions by default (256, 512 or 2,048 available). Always pass **`input_type`**: `"query"` for questions and `"document"` for chunks; Voyage adds a retrieval instruction to queries. A request takes up to 1,000 texts; `kb` batches 128 at a time so a failed batch is cheap to retry. voyage-4 costs $0.06 per million tokens after the free 200 million.
- **`HashEmbedder`:** no model and no network. Words and word pairs are hashed into 1,024 buckets. It can only match *shared words*, which makes it a lexical baseline: the tests use it, and it shows exactly what a semantic model adds.
- **`CachedEmbedder`:** wraps either, storing every vector in SQLite by (model, input type, text). Re-indexing after editing one document only pays for the chunks that changed, and recorded evals can replay their query vectors offline.

### The index

`VectorIndex` is a numpy matrix and a dot product: vectors are normalised, so the dot product *is* cosine similarity. Brute force is exact and fast enough for the first hundred thousand chunks or so; Week 15 moves to a database when you need concurrency and filters at scale. The manifest records which embedder built the index, and loading it with a different one raises `EmbedderMismatch`. Comparing vectors from two models is the classic silent RAG bug: everything runs, and the results are garbage.

### How deep to look (lexical baseline)

| k | hit@k | MRR |
| --- | --- | --- |
| 1 | 55.2% | 0.552 |
| 3 | 79.3% | 0.667 |
| 5 | 93.1% | 0.699 |
| 10 | 100% | 0.708 |

A larger k finds more but sends the model more text (cost, and more chances to be distracted). Week 15’s reranker gets you a large k for searching and a small k for answering.

### Exercise 2.1: semantic against lexical

Build the Voyage index and compare the two `eval-retrieval` tables kind by kind. Predict first: where will Voyage win clearly, and where might the hash baseline tie or even win?

- What to look for

  Expect Voyage to win on **paraphrase** (“the truck showed up without the lift”) and probably **multi**. Expect the baseline to hold up on **lookup**, and on exact tokens such as “$35”, “UN1263” or “Carta Porte”, which embeddings sometimes blur. That pattern is exactly why Week 15 combines both (hybrid search). Note your actual numbers in the README; I couldn’t run Voyage from my workspace, so yours are the first real ones.

### Exercise 2.2: forget input\_type

Temporarily embed queries with `input_type="document"` (both index and queries the same way), rebuild, and re-run the eval. What changed? Then put it back.

- What to look for

  Usually a small but real drop, largest on short questions. Queries and documents look different (a question is short and asks; a chunk is long and states), and the query instruction helps the model bridge them. It’s a one-word mistake that costs a few points of recall, and nothing errors to tell you.

### Exercise 2.3: smaller vectors

Voyage can return 256-dimension vectors. What do you gain, what might you lose, and how would you decide for a customer with 20 million chunks?

- Solution

  You gain a quarter of the storage and memory, and faster search: 20M × 1,024 × 4 bytes is about 82 GB of floats, against about 20 GB at 256 dimensions. You may lose some retrieval quality. Decide by running the *same eval* at both sizes: if hit@5 and MRR hardly move, take the smaller vectors. Voyage also offers int8 and binary output types, for the same trade-off pushed further.

## Lesson 3: Answers with citations, or “I don’t know” (2 hours)

### Search results as content blocks

The Claude API has a content block made for RAG. `answer.py` sends each retrieved chunk as one:

```python
{"type": "search_result",
 "source": "kb://claims-2026#deadlines",          # a stable id you can look up
 "title": "Damage and loss claims policy (2026) > Deadlines (effective 2026-07-01)",
 "content": [{"type": "text", "text": "Visible damage must be noted..."},
             {"type": "text", "text": "Claims must be filed within 9 calendar days..."}],
 "citations": {"enabled": True}}
```

The reply’s text blocks then carry `citations` of type `search_result_location`: the source, the title, the cited text, and which blocks of which result were cited. Claude cites **whole text blocks**, never parts of one, so `kb` sends one block per paragraph. Smaller blocks give more precise citations. All results in a request must use the same citations setting. The same blocks can be returned from a **tool** (the agent weeks use that), but never placed in an assistant message.

### Two layers of “I don’t know”

1. **A score gate** (`min_score`): if the best chunk scores below a threshold, don’t call the model at all. It’s free and fast, but only as good as your scores.
2. **The model’s own abstention:** the system prompt says to answer only from the results and, if they don’t answer the question, to reply with one exact sentence. The code recognises that sentence and drops any citations.

The lexical baseline shows why the gate needs a semantic model and calibration. Among my runs, some answerable questions had a top score as low as 0.09, while “What is ShipFast’s stock price?” scored 0.24, because the word “ShipFast” appears everywhere. No threshold separates those, so with the hash embedder `kb` leaves the gate off and relies on the model.

### Exercise 3.1: calibrate the gate

With the Voyage index, print the top-1 score for every question (`kb search` on each, or a short script). Plot or list answerable against unanswerable. Where would you put `min_score`, and what does each kind of mistake cost ShipFast?

- What to look for

  With a semantic model the two groups usually separate better, but rarely perfectly. A threshold too high refuses real questions (an agent loses a minute and some trust). Too low, and it lets the model see irrelevant text, where its own abstention is the second guard. A sensible setting puts the gate just below the lowest answerable score you’d hate to refuse, and keeps the model’s abstention on. Write the numbers in your README; 32 questions is a small sample, so revisit it as the question set grows.

### Exercise 3.2: the stale policy

Ask “How many days do I have to file a damage claim?” with the hash index. Look at what it retrieves (`kb search`), then at what the model answers. Why is this the most dangerous failure in the whole system?

- Solution

  The top hits are from the **2025** policy (30 days), because its wording overlaps the question just as much. If the 2026 chunk isn’t retrieved at all, a perfectly behaved model will cite the old policy and say 30 days, confidently and with a citation, so it *looks* trustworthy. The prompt’s “prefer the later effective date” only helps if both versions are in front of it. The real fix is in retrieval: excluding superseded documents raised MRR on the stale questions from 0.25 to 0.53 in my run, and Week 15 builds that properly.

## Lesson 4: Evaluating RAG (2 hours)

**The point:** measure retrieval and answers **separately**. If retrieval misses, no prompt can save the answer; if retrieval is good and answers are bad, fix the prompt or model, not the index.

**Retrieval metrics** (`score_retrieval`), at section level, over the 29 answerable questions:

- **hit@k:** did at least one relevant section appear in the top k?
- **recall@k:** what share of *all* relevant sections appeared? This matters for multi-section questions.
- **MRR:** the mean of 1 ÷ rank of the first relevant result. A rank-1 hit scores 1, rank 2 scores 0.5, and a miss scores 0. It rewards putting the answer first.

The lexical baseline, as my run measured it:

| Kind | n | hit@5 | recall@5 | MRR |
| --- | --- | --- | --- | --- |
| lookup | 15 | 100% | 100% | 0.81 |
| paraphrase | 9 | 88.9% | 88.9% | 0.67 |
| multi | 2 | 100% | 100% | 0.67 |
| stale | 3 | 66.7% | 66.7% | 0.25 |
| **all** | **29** | **93.1%** | **93.1%** | **0.70** |

**Answer metrics** (`score_answers`), over all 32 questions: did it abstain exactly when it should; how many answers carry a citation; and **citation precision** (how many citations point at a labelled relevant section). What isn’t measured yet is whether the *words* of the answer are right and supported by what it cites. That needs a judge (people, or a carefully checked LLM judge), which is Week 16.

One more failure hides in the baseline’s results: for “How much is a liftgate?”, the **internal** liftgate procedure ranks above the public price list. A customer-facing bot would quote internal operations text. Permissions are a retrieval problem too, and Week 15 handles them.

### Exercise 4.1: sort the misses

Run `kb eval-retrieval` for both embedders and put every “not first” line into one of four buckets: vocabulary mismatch, wrong version (stale), wrong audience, or chunking. Which bucket does Voyage shrink, and which does it leave alone?

- What to look for

  Semantic embeddings mostly shrink the vocabulary bucket. They do nothing for stale versions or wrong audiences, because the old policy and the internal procedure *are* relevant to the words of the question. Those need metadata filters, not better vectors. That split is the plan for Week 15.

### Exercise 4.2: real questions

Take five real-sounding questions from P2’s helpdesk tickets (for example, the “Where is my shipment?” and “Invoice” topics), label their relevant sections (or `[]` if the knowledge base can’t answer them), and add them to `tools/write_questions.py`. How do the baselines do on questions you didn’t write with the documents open?

- What to look for

  Usually worse, which is the point. Questions written while reading the documents borrow their words. Real users don’t, and your eval should look like your users.

## Build: kb in seven stages (9 hours)

| Stage | You write | Tests | Time |
| --- | --- | --- | --- |
| 1 | TODO 1 `chunk_section` | `tests/test_ingest.py` | 1 hr |
| 2 | TODO 2 `HashEmbedder._vector` | `tests/test_embed.py` (first 2) | 1 hr |
| 3 | TODO 3 `VoyageEmbedder._embed`, TODO 4 `CachedEmbedder` | `test_embed.py` | 1.5 hr |
| 4 | TODO 5 `VectorIndex.search`; then `kb eval-retrieval --embedder hash` | `test_index.py` | 1 hr |
| 5 | TODO 6 `search_result_blocks`, TODO 7 `parse_reply` | `test_answer.py` | 1.5 hr |
| 6 | TODO 8 `rank_metrics` | `test_evals.py`, `test_cli.py` | 1 hr |
| 7 | Live: the Voyage index, both evals, `kb ask`, recorded answers, README | All 22 tests | 2 hr |

**Stage 7, live:**

```bash
uv run kb index --embedder voyage                 # 59 chunks; run it again: all cached
uv run kb eval-retrieval --embedder voyage
uv run kb ask "We found broken items after the driver left. What now?" --embedder voyage
uv run kb ask "Do you ship to Alaska?" --embedder voyage
uv run kb eval-answers --embedder voyage --record
```

Check the citations by hand for five answers: does the cited text actually support the sentence it’s attached to? Commit `cassettes/`. To replay the answer eval on another machine you also need `.kb_cache.sqlite` (it holds the query vectors), or a Voyage key to re-embed them. Your README gets both retrieval tables side by side, the answer report, your chosen `min_score` and why, and the known limits (stale documents and permissions are next week).

### Stretch goals

1. **Contextual chunks.** Have Haiku write one sentence of context for each chunk (“This section of the 2026 claims policy sets filing deadlines”) and embed it with the chunk. Anthropic has published this technique as “contextual retrieval”. Measure it against plain headers.
2. **A second source.** Index P2’s solved helpdesk tickets as another corpus, with `audience: internal`, and see what that does to the policy questions.
3. **A UI.** A Streamlit page for `kb ask` that shows each citation, expandable to the full chunk.
4. **Local embeddings.** Add a `sentence-transformers` embedder (it runs on your laptop, with no API) and compare it with Voyage and the hash baseline.

## Customer drill and writing task (5 hours)

### Role-play: “Why did the bot say 30 days?” (45 minutes)

**Setup:** Kim leads ShipFast’s support team. Yesterday the pilot assistant told an agent that customers have 30 days to file a damage claim; the agent passed it on, and the customer filed on day 20. Kim wants to know what happened and whether she can trust the assistant at all.

**Your goals:**

1. Explain the root cause without jargon: an outdated policy was still in the library, and the search found it.
2. Give the fix (exclude superseded documents, show effective dates in answers) and the check that proves it (the stale questions in the eval).
3. Agree what happens to this customer’s claim. It’s not your call, but you can propose who should decide.

**To start:** message me “Start Week 14 role-play”.

### Decomposition case: “Our field technicians need answers from 20 years of equipment manuals” (45 minutes, timed)

Thirty thousand PDFs: scanned manuals, wiring diagrams, service bulletins that override older ones, in English and Spanish. Technicians ask on their phones, often with poor signal. Write out the ingestion plan, chunking strategy, how you’d handle superseded bulletins and diagrams, the eval you’d build first, offline or poor-signal options, and a four-week plan. Then message me “Review my Week 14 case”.

### Writing: a RAG design note (2 hours)

One page for ShipFast’s head of support and IT lead: what’s in the knowledge base, how documents become chunks, which embedding model and why, how answers cite and when they refuse, your eval numbers with their limits, and the two known risks (stale documents, internal documents reaching customers) with the plan for each.

## Done when

- [ ] Exercises 1.1 to 4.2 attempted, each before opening its solution
- [ ] All 22 tests pass, and `ruff check` is clean
- [ ] Retrieval evaluated with both embedders; answers recorded and replayable
- [ ] `min_score` chosen from data, with the reasoning written down
- [ ] Five citations checked by hand
- [ ] README, role-play, case and design note done

**Next week:** Week 15, RAG II. Production retrieval: hybrid search (keywords plus vectors), reranking, query rewriting, metadata filters for versions and permissions, incremental indexing, and pgvector.

## Sources (checked 20 December 2026)

- [Search results](https://platform.claude.com/docs/en/build-with-claude/search-results): the `search_result` block and its citations
- [Voyage AI embeddings](https://docs.voyageai.com/docs/embeddings): models, dimensions, input types, batch limits
- [Voyage AI pricing](https://docs.voyageai.com/docs/pricing): prices and free tokens
