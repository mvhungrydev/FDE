# docex: Week 13 starter

ShipFast receives thousands of documents a week: bills of lading (some scanned and
OCR'd, some forwarded in emails, one in Spanish) and damage claims written however
customers feel like writing them. Someone types them into systems by hand. This week
you replace the typing with extraction that is schema-enforced, validated, repaired,
grounded, evaluated field by field, and honest about what it couldn't do.

## Setup (Mac or WSL)

```bash
uv sync
uv run pytest -q          # starter: 27 failed, 6 passed (no API key needed)
```

`llmdesk` (your Week 12 package) installs from your GitHub repo at tag v0.1.0. If you
haven't pushed it, change `[tool.uv.sources]` to
`llmdesk = { path = "../llmdesk", editable = true }`.

## Your eight TODOs

| TODO | File | What |
| --- | --- | --- |
| 1 | `schemas.py` `BillOfLading.totals_add_up` | cross-field rules the API can't enforce |
| 2 | `extract.py` `load_document` | text in `<document>` tags; PDFs as document blocks |
| 3-4 | `extract.py` `extract` (loop) | stop reasons, validation, repair turns, the document-at-fault rule |
| 5 | `extract.py` `extract` (routing) | grounding and business rules decide ok or review |
| 6 | `grounding.py` `found_in` | is a value really in the document? |
| 7 | `evals.py` `same` | per-field scoring policies |
| 8 | `batch.py` `run_folder` | a thread pool where one bad document can't stop the rest |

`solutions/` mirrors the repo: copy a file over to check your work.

## Live commands (need ANTHROPIC_API_KEY)

```bash
uv run docex extract data/docs/bol-02.txt     # the OCR-garbled one
uv run docex run data/docs --out results      # all 14, four at a time
uv run docex eval --record                    # score against data/labels (a few cents)
uv run docex eval                             # replay: offline, free
```
