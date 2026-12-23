# Week 15: RAG II, production retrieval

**Phase 3, week 4 of 10.** Week 14’s knowledge base worked on a demo and failed in exactly the ways real ones fail: customers’ words didn’t match the documents’ words, an outdated policy outranked the current one, and internal documents turned up for public questions. This week fixes each failure with the technique built for it, and measures what each technique is actually worth, because every stage costs latency and money.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Four lessons: hybrid search, access rules and versions, reranking and query rewriting, keeping it running (incremental indexing and pgvector) |
| Build | 9 | `kb` v0.2: eight TODOs in seven stages, then the ablation with Voyage |
| Customer drill | 3 | Security review role-play, plus a decomposition case |
| Write | 2 | A retrieval evaluation report |

| Week 14 failure | This week’s fix |
| --- | --- |
| Customers’ words aren’t the documents’ words | Query rewriting, reranking, and hybrid search |
| Exact codes (SH-numbers, UN numbers, “Carta Porte”) | BM25 keyword search |
| Superseded policy outranks the current one | Effective-date rules, applied before ranking |
| Internal documents reach the public | Audience rules, applied before ranking |
| A full rebuild for every typo | Incremental sync |
| A numpy file doesn’t scale or share | pgvector in PostgreSQL |

**Starter pack:** `week15-kb-v2.zip` (sent in the chat alongside this tab). It includes a reference copy of the Week 14 code; keep yours if you prefer and copy the new files in (the README lists them).

```bash
unzip week15-kb-v2.zip && cd kb
uv sync
uv run pytest -q           # starter: 17 failed, 24 passed

# pgvector, once (its test is skipped until this is done):
brew install pgvector                                   # Mac
sudo apt install postgresql-16-pgvector                 # WSL (Ubuntu 24.04)
psql -d shipfast -c "CREATE EXTENSION vector;"          # as a Postgres superuser
```

I installed the Ubuntu package in my workspace to test this week. It’s pgvector 0.6.0, which matters in Lesson 4. Check yours with `SELECT extversion FROM pg_extension WHERE extname = 'vector';`.

## Lesson 1: Hybrid search (2 hours)

**The point:** vectors match *meaning*; keywords match *words*. Each fails where the other shines, so production systems run both and fuse the results.

### BM25, from scratch

`bm25.py` implements the ranking behind most search engines. For each query term in a chunk it adds:

```
idf(term) × tf × (k1 + 1) / (tf + k1 × (1 − b + b × chunk_length / average_length))
```

- **idf:** rare words count more (“Carta” is worth far more than “shipment”).
- **k1** (1.5): each repeat of a word counts less than the last.
- **b** (0.75): long chunks don’t win just by containing more words.

It needs no model, costs nothing per query, and is very good at exact identifiers, which embeddings tend to blur.

### Reciprocal rank fusion

You can’t add a BM25 score (0 to about 20) to a cosine similarity (−1 to 1). **RRF** ignores scores and uses ranks: each list gives a chunk 1 / (60 + rank), and the totals decide. A chunk near the top of both lists beats one at the top of only one. The 60 comes from the original paper and stops rank 1 from dominating.

### What it did (offline, with access rules on, k=5, as of 1 December 2026)

| Pipeline | hit@5 | MRR | Stale MRR |
| --- | --- | --- | --- |
| vector (hash) | 100% | 0.81 | 0.78 |
| BM25 | 100% | 0.90 | 0.83 |
| hybrid (hash + BM25) | 100% | 0.90 | 0.83 |

Hybrid adds nothing *here*, and that’s an instructive result. The hash “embedder” is itself lexical, so fusing two keyword signals gives little new. Fusion pays off when the signals **disagree usefully**: semantic vectors catch the paraphrases, and BM25 catches the codes. That’s your Voyage run in Build Stage 7, and the first real numbers for it will be yours.

### Exercise 1.1: why not average the scores?

Suppose you normalised both score lists to 0–1 and averaged them instead of using RRF. Name two ways that goes wrong.

- Solution

  (1) Score distributions differ by query: one query’s best BM25 score is 4, another’s is 19, so min-max normalisation makes “weak best match” look as strong as “perfect match”. (2) One very high outlier in either list squashes every other score towards zero, so that list effectively decides alone. RRF needs no tuning and is robust to both, which is why it’s the default. Weighted score fusion can beat it, but only with an eval to tune the weights.

### Exercise 1.2: find each one’s blind spot

Write one question that BM25 answers and Voyage misses, and one the other way round. Check both with `kb search` on each index.

- What to look for

  BM25 wins on rare exact tokens: “CFDI complement”, “class 6.1 packing group III”, a specific dollar amount. Voyage wins on questions that share no words with the answer: “the truck came without the lift thing”, “stuff got wrecked after the driver left”. If you can’t find a Voyage miss, try very short questions and identifiers.

## Lesson 2: Access rules and versions (2 hours)

**The point:** “who may see this” and “is this the version in force” are retrieval rules, not answer rules. Get them wrong and a correct, well-cited answer quotes the wrong policy, or shows a customer what ShipFast pays its carriers.

`access.py` defines a `Viewer` (which audiences, and as of which date) and an `AccessPolicy` that allows a chunk only if:

1. its audience is one the viewer may see;
2. its document is already effective on that date;
3. it isn’t superseded by a newer document that is itself in force on that date.

Rule 3 gives you **time travel** for free: asked as of 1 March 2026, “How many days do I have to file a damage claim?” correctly comes from the 2025 policy (30 days), because the 2026 one didn’t apply until 1 July. A test proves it.

### Filter before ranking, never after

The tempting shortcut is to take the top 5, then drop what the viewer can’t see. I measured both on the 32 questions, each asked by its own audience:

| Approach | hit@5 | Results per question |
| --- | --- | --- |
| Filter after retrieval | 93.1% | 3.6 on average, as few as 1 |
| Filter before ranking | 100% | always 5 |

And the security result, from asking every internal question as a member of the public:

| Pipeline | Internal questions that leaked internal chunks |
| --- | --- |
| vector, no access rules | 100% (4 of 4) |
| any pipeline with access rules | 0% |

Access rules were the biggest single improvement in my offline runs: MRR went from 0.70 to 0.81, and stale MRR from 0.25 to 0.78. The cheapest fix in RAG is often metadata, not a smarter model.

### Where the viewer comes from

From the authenticated identity, never from the conversation. In production, `Viewer.audiences` comes from the user’s identity-provider groups (Week 10’s `roles_from_claims`), set by your server. A user typing “I’m a ShipFast employee” changes nothing, and the model never decides access: it only sees what retrieval was allowed to return. Log what each user’s queries retrieved, so the security team can audit it.

### Exercise 2.1: predict the shortcut

Before reading the table above: if you filter *after* taking the top 5, which kinds of question suffer most, and why?

- Solution

  The **stale** questions (the 2025 policy fills the top slots, then gets filtered out, leaving little or nothing of the 2026 one), and public questions whose wording matches internal procedures (“How much is a liftgate?” against the internal liftgate procedure). Both have plausible-but-forbidden chunks crowding the top, which is exactly when post-filtering empties the list.

### Exercise 2.2: trace a forbidden question

A customer asks “What does ShipFast pay Lone Star Freight per mile?”. Trace it through `kb ask --as public`: what does retrieval return, what does the model see, and what does the customer get?

- Solution

  Retrieval runs with the public viewer, so the internal partner agreement is excluded before ranking; the top 5 are the nearest *public* chunks (probably the cross-border page, which mentions Lone Star). The model sees nothing about rates and, following its rules, replies “I can’t find that in ShipFast’s documents.” The customer learns nothing confidential, and no prompt was trusted to keep the secret.

### Exercise 2.3: one assistant, many customers

ShipFast wants each customer’s contract and SLA in the knowledge base, visible only to that customer and to staff. Extend the design.

- Solution

  Add `tenant` to the front matter (`tenant: CRM-00579`, or `all` for shared documents) and `tenants: frozenset[str]` to `Viewer`. `allows` then requires `tenant == "all"` or `tenant in viewer.tenants`, with staff getting every tenant. Set `viewer.tenants` from the authenticated user’s account, as P2 resolved it. Add a leak test per tenant: every customer’s contract questions, asked as a *different* customer, must return nothing from that contract. In pgvector, add a `tenant` column and an index on it (Lesson 4).

## Lesson 3: Reranking and query rewriting (2 hours)

### Rerank: search wide, then read carefully

An embedding model encodes the question and each chunk *separately*, then compares vectors: fast, but blunt. A **reranker** reads the question and one candidate *together* and scores how well that chunk answers that question: slower, and much sharper. So the pattern is to retrieve about 30 candidates cheaply, rerank them, and keep the best 5.

- **`VoyageReranker`:** Voyage’s `rerank-3`, a model trained for exactly this. It has a 32,000-token context and takes up to 1,000 documents per request. It costs $0.05 per million tokens, with 200 million free. One query over 30 chunks of about 120 words is a few thousand tokens.
- **`LLMReranker`:** one Haiku call scores all candidates 0–3 with structured output. It’s handy when you can’t add another vendor; about $0.0005 a query at Haiku prices. Unknown or missing passages score 0, and a refusal keeps the original order: a reranker must never make results *disappear*.

The retriever reranks against the **original question**, not the rewritten queries, because the user asked the question, not your rewrite.

### Rewrite: search with the company’s words

`rewrite.py` asks Haiku for up to two extra queries in the documents’ vocabulary (“concealed damage reporting deadline” for “we found broken stuff after the driver left”). The retriever searches with all of them and fuses everything with RRF. Rewriting is an optimisation, so any failure falls back to the original question, never an error.

### Every stage costs something

| Stage | Typical cost per query | What it buys |
| --- | --- | --- |
| access rules | nothing | correctness and security |
| BM25 | nothing (in memory) | exact terms |
| vector search | one embedding call (or cached) | meaning |
| rewrite | one Haiku call: latency, then about $0.0002 | vocabulary gaps |
| rerank | one call: latency, then fractions of a cent | ordering |

`kb eval-configs` prints the pipelines side by side. Ship a stage only when the table says it earns its latency.

### Exercise 3.1: rerank on what?

Why does `Retriever.retrieve` pass the original `question` to the reranker, not one of the rewritten queries? Give a case where reranking on a rewrite goes wrong.

- Solution

  A rewrite is your guess at what the user meant. If it’s off (“concealed damage” for a question that was really about *visible* damage noted on the receipt), reranking on it promotes the wrong section confidently. Rewrites widen the net; the original question should judge the catch.

### Exercise 3.2: a latency budget

ShipFast’s agents use the assistant in a chat sidebar and expect answers within about 3 seconds. Sketch where the time goes in the full pipeline (rewrite, two searches, rerank, answer), and decide what you’d keep. What would you measure to settle it?

- What to look for

  The answer generation is the big, unavoidable cost; streaming it (Week 12) makes it feel fast. Rewrite and rerank each add a network round trip. Measure p50 and p95 latency per stage (add timings to `retrieve`), alongside the eval gains from `eval-configs`. A common outcome: keep hybrid and rerank, and use rewriting only when the first search returns weak results, so most queries never pay for it.

## Lesson 4: Keeping it running: incremental indexing and pgvector (2 hours)

### Incremental sync

Documents change every week, and rebuilding everything to fix a typo is slow, costly, and briefly leaves you without an index. `incremental.py` hashes each document (front matter *and* body), compares the hashes with the last sync, reuses the chunks and vectors of unchanged documents, re-embeds only new and changed ones, and drops deleted ones.

A test checks it on a copy of the knowledge base. A first sync embeds all 59 chunks; a second embeds none. Editing the FAQ and deleting the liftgate procedure then embeds just the FAQ’s 4 chunks, removes the procedure’s 3, and reuses the other 52 byte-for-byte.

Why hash the front matter too? Because changing a document’s `audience` from public to internal changes nothing in its text. A body-only hash would skip it, and the old public copy would keep leaking.

### pgvector

`pgstore.py` puts the same chunks in PostgreSQL. One table holds the chunk text, metadata columns (audience, effective date, superseded\_by) and a `vector(1024)` column with an **HNSW** index (`vector_cosine_ops`). The search uses `ORDER BY embedding <=> query LIMIT k`, where `<=>` is cosine distance, and the access rules are plain SQL in the `WHERE` clause. `replace_docs` deletes and re-inserts a document’s chunks in one transaction, so readers see the old version or the new one, never half of each. A test checks pgvector against the numpy index for three different viewers: the results are identical.

What a database adds: many readers and writers at once, filters next to the vectors, transactions, backups, and a team that already knows how to run it. What to watch:

- **HNSW is approximate.** It trades a little recall for speed; at large scale, tune `hnsw.ef_search` and measure recall against exact search on a sample.
- **Selective filters can return fewer than k rows.** The index finds nearest neighbours first and applies `WHERE` afterwards, so a filter that matches 1% of rows can leave you short. Newer pgvector versions (0.8 and later) add iterative index scans for exactly this; the Ubuntu 24.04 package is 0.6.0. For small tenants or very selective filters, exact search (no index) or a partial index per tenant is fine.

Rules of thumb, to be checked with your own measurements: numpy up to around a hundred thousand chunks in one process; pgvector when you already run Postgres and need filters and transactions, up to tens of millions of vectors; a dedicated vector database beyond that, or when you need its specific features.

### Exercise 4.1: prove the sync

With the Voyage index built, edit one sentence in `kb/policies/pickups.md` and run `kb sync --embedder voyage`. What should the report say? How do you confirm the new sentence is searchable?

- Solution

  Changed: `pickups`, with only its chunks embedded (4) and every other chunk reused. Confirm with `kb search` for words from your new sentence: the edited chunk should come first. The `CachedEmbedder` underneath means even a full rebuild would pay only for the changed text, but `sync` also avoids re-chunking and rewriting everything.

### Exercise 4.2: one table or many?

For Exercise 2.3’s 400-customer design, would you put all tenants in one pgvector table or one table per tenant? Argue both sides, then pick.

- What to look for

  One table: simple, shared documents stored once, one index to tune. But filters on `tenant` hit the selective-filter problem, and one mistake in a WHERE clause exposes everyone. Per-tenant tables (or schemas): strong isolation and exact search per tenant. But 400 tables to migrate, and shared documents duplicated. A common middle path: one table with a `tenant` column, a B-tree index on it, partial HNSW indexes for the largest tenants, and Postgres row-level security as a second lock behind the application’s filter.

## Build: kb v0.2 in seven stages (9 hours)

| Stage | You write | Tests | Time |
| --- | --- | --- | --- |
| 1 | TODO 1 `BM25Index.scores`, TODO 2 `rrf` | `test_w15_components.py` (first 3) | 1.5 hr |
| 2 | TODO 3 `AccessPolicy.allows` | `test_w15_components.py` (access) | 1 hr |
| 3 | TODO 4 `LLMReranker.rerank` | `test_w15_components.py` (rerank) | 1 hr |
| 4 | TODO 5 `Retriever.retrieve`, TODO 8 `leak_rate` | `test_w15_pipeline.py` | 2 hr |
| 5 | TODO 6 `sync` | `test_incremental_sync` | 1.5 hr |
| 6 | TODO 7 `PgVectorStore.search`; install pgvector | `test_pgvector_store_matches_numpy` | 1 hr |
| 7 | Live: the ablation with Voyage, then the README | All 41 tests | 1 hr |

**Stage 7, live:**

```bash
uv run kb eval-configs --embedder hash                                # offline reference
uv run kb eval-configs --embedder voyage --reranker voyage --rewrite   # the real table
uv run kb ask "How long do I have to file a claim?" --as public --embedder voyage
uv run kb ask "How long do I have to file a claim?" --as public --as-of 2026-03-01 --embedder voyage
uv run kb ask "What do we pay Lone Star per mile?" --as public --embedder voyage
uv run kb pg-load --embedder voyage && uv run kb pg-search "liftgate" --as public --embedder voyage
```

Your README gets both ablation tables (hash and Voyage), your decision on which stages to ship with the latency and cost reasoning, and the leak test result.

### Stretch goals

1. **Tenants.** Implement Exercise 2.3 end to end, including the per-tenant leak test and the pgvector column.
2. **Stage timings.** Add per-stage latency to `retrieve` and a p50/p95 line to `eval-configs`.
3. **Adaptive rewriting.** Rewrite only when the top fused score is weak, and measure what it saves.
4. **Answers on top.** Run Week 14’s answer eval over the Week 15 retriever, and compare citation precision.

## Customer drill and writing task (5 hours)

### Role-play: “Security review before launch” (45 minutes)

**Setup:** Priya is ShipFast’s IT security lead. Customers get the assistant next month unless she says no. She’s thorough and polite, and she has read about prompt injection.

**Your goals:**

1. Show how access is enforced: viewer from identity, filters before ranking, and the leak test with its result. Explain why the model never decides what anyone may see.
2. Answer “what if someone puts instructions inside a document?”: documents are data in `search_result` blocks, the prompt says so, and retrieval can’t reach anything the viewer couldn’t anyway.
3. Handle “where does our data go, and is it kept?” honestly: name the vendors (Anthropic, Voyage) and promise their actual data-handling documents, not your memory of them.

**To start:** message me “Start Week 15 role-play”.

### Decomposition case: “One assistant for 400 customers, each with their own contracts” (45 minutes, timed)

Write out the data model, how documents get their tenant, how the viewer is derived, the storage choice (Exercise 4.2), the eval and leak tests per tenant, how a contract amendment flows through to answers, and a four-week plan. Then message me “Review my Week 15 case”.

### Writing: a retrieval evaluation report (2 hours)

One page: your Voyage ablation table, the stages you’d ship and why (accuracy, latency, cost), the leak and time-travel test results, the known limits (32 questions, synthetic documents), and what you’d measure in the first month of real use.

## Done when

- [ ] Exercises 1.1 to 4.2 attempted, each before opening its solution
- [ ] All 41 tests pass, including the pgvector test (not skipped), and `ruff check` is clean
- [ ] Ablation run with Voyage and a reranker; stages chosen with reasons
- [ ] Leak rate 0% and time travel demonstrated with `kb ask`
- [ ] `kb sync` shown re-embedding only a changed document
- [ ] README, role-play, case and report done

**Next week:** Week 16, evals: golden sets, LLM-as-judge (and how to check the judge), regression suites in CI, and finally scoring whether answers are *right*, not just retrieved and cited.

## Sources (checked 20 December 2026)

- [Voyage AI reranker](https://docs.voyageai.com/docs/reranker): rerank-3 models, limits and usage
- [Voyage AI pricing](https://docs.voyageai.com/docs/pricing): embedding and rerank prices, free tokens
- [pgvector](https://github.com/pgvector/pgvector): HNSW indexes, distance operators, filtering and iterative scans
