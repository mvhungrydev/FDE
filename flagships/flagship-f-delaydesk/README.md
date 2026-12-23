# Flagship F: Delay Desk — starter

The correctness core of a delay desk: tracing a delay back through an aircraft's day,
the cause the airline reported, a delay-risk model with a time-based split and a leakage
check, and the agreement between the desk's explanations and the reported causes.

```bash
uv sync
uv run pytest -q                                         # starter: 9 failed
uv run delaydesk why N105LS 2026-09-06 LS1053            # after the TODOs
uv run delaydesk eval                                    # agreement with reported causes
uv run delaydesk train                                   # test AUC on future flights
```

| TODO | File | What |
|---|---|---|
| 1 | `chain.py` `trace` | the delay chain, root first |
| 2 | `causes.py` `reported_cause` | the airline's main reported cause |
| 3 | `model.py` `check_features` | features that leak the answer |
| 4 | `model.py` `split_by_time` | train on the past, test on the future |
| 5 | `evals.py` `agrees` | does an explanation match the reported cause? |

`data/flights.csv` is synthetic, shaped like BTS on-time records, and made by
`data/make_data.py` (fixed seed). `solutions/` mirrors `src/`.
