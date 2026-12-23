# Flagship E: Contract Risk Reviewer — starter

The correctness core of a contract review assistant: exact citations (a quote that is
not in the contract is rejected), playbook positions, a redline, a review log where a
named person decides every finding, and precision and recall per clause type against
expert-labelled spans in the style of CUAD.

This assists contract reviewers. It is not legal advice.

```bash
uv sync
uv run pytest -q                                  # starter: 22 failed
uv run redline review contracts/acme-saas.txt     # after the TODOs
uv run redline eval
```

| TODO | File | What |
|---|---|---|
| 1 | `cite.py` `locate` | find the quote, forgiving spacing and curly quotes only |
| 2 | `playbook.py` `assess` | preferred, acceptable, unacceptable or needs review |
| 3 | `redline.py` `render` | the marked-up contract |
| 4 | `review.py` `ReviewLog.decide` | the reviewer's rules |
| 5 | `evals.py` `score` | precision and recall per clause type |

`contracts/` holds two invented contracts; `predictions.json` is a sample model output
with one invented quote and one unknown clause type. `solutions/` mirrors `src/`.
