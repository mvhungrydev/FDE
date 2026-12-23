# kb: Week 14 starter

ShipFast's policies, service guides and procedures (16 documents in `kb/`) become a
knowledge base that answers questions with citations, or says it doesn't know.
You build every layer yourself: chunking, embeddings, a vector index, cited answers,
and evals for retrieval and answers separately.

## Setup (Mac or WSL)

```bash
uv sync
uv run pytest -q          # starter: 11 failed, 7 errors, 4 passed (no API keys needed)
```

`llmdesk` (Week 12) installs from your GitHub repo at tag v0.1.0; see Week 13's README
if you need the local-path switch. For live runs you need `ANTHROPIC_API_KEY` and a
Voyage AI key (`VOYAGE_API_KEY`, from dash.voyageai.com; voyage-4 includes 200M free
tokens, far more than this course uses).

## Your eight TODOs

| TODO | File | What |
| --- | --- | --- |
| 1 | `ingest.py` `chunk_section` | pack paragraphs; window long ones with overlap |
| 2 | `embed.py` `HashEmbedder._vector` | the offline lexical baseline |
| 3 | `embed.py` `VoyageEmbedder._embed` | batched API calls, document vs query |
| 4 | `embed.py` `CachedEmbedder._get_or_embed` | never pay for the same vector twice |
| 5 | `index.py` `VectorIndex.search` | top-k by cosine, with a filter |
| 6 | `answer.py` `search_result_blocks` | retrieved chunks as citable search results |
| 7 | `answer.py` `parse_reply` | answer text plus de-duplicated citations |
| 8 | `evals.py` `score_retrieval` | hit@k, recall@k, MRR |

`solutions/` mirrors the repo.

## Commands

```bash
uv run kb eval-retrieval --embedder hash        # offline baseline
uv run kb index --embedder voyage               # embeds 59 chunks (cached afterwards)
uv run kb eval-retrieval --embedder voyage
uv run kb search "claim deadline" --embedder voyage
uv run kb ask "How long do I have to file a damage claim?" --embedder voyage
uv run kb eval-answers --embedder voyage --record
uv run kb eval-answers --embedder voyage        # replay
```
