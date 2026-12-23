# Flagship B: Ask the City — starter

The correctness core of a text-to-SQL desk over open city data: a semantic layer that
defines every metric once, a parsed SQL guard plus an engine lockdown, an honest planner
that refuses rather than guesses, and evals that compare numbers with hand-written
reference queries.

```bash
uv sync
uv run pytest -q          # starter: 17 failed, 3 passed
uv run askcity eval       # after the TODOs: 6/6 numbers right, 3/3 refusals
```

| TODO | File | What |
|---|---|---|
| 1 | `semantic.py` `Layer.compile` | metric query to parameterised SQL |
| 2 | `guard.py` `check` | one SELECT, allowed tables only, a row limit |
| 3 | `plan.py` `plan` | the model's tool call to a query, or a refusal |
| 4 | `evals.py` `same_rows` | compare result sets fairly |
| 5 | `evals.py` `score` | accuracy and both kinds of refusal mistake |

`data/` is synthetic and shaped like a city's 311 and permit exports; the guide in the
curriculum doc shows how to load the real ones. `solutions/` mirrors `src/`.
