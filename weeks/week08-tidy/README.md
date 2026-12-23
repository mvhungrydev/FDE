# Week 8 starter pack: tidy

starter/    A NEW repo called tidy.
              data/legacy_crm.csv      the old CRM export (Windows-1252, semicolons, chaos)
              data/web_signups.jsonl   website sign-ups that overlap the CRM
              data/expected.json       the ground truth your pipeline must reproduce
              src/tidy/load.py         provided: maps both sources to one raw shape
              src/tidy/clean.py        cleaning rules (TODOs, clean_name is a worked example)
              src/tidy/validate.py     the Pandera schema (TODO)
              src/tidy/dedupe.py       linking and merging duplicates (TODOs)
              src/tidy/pipeline.py     provided: runs it all and reports with DuckDB
solutions/  Worked answers for every module.

Quick start (Mac or WSL):

    cp -r starter ~/code/tidy && cd ~/code/tidy
    git init && uv sync && uv run pre-commit install
    uv run pytest -q | tail -1      # 19 failing: your to-do list
    git add . && git commit -m "chore: starter project from week 8 pack"

When everything passes:
    uv run python -m tidy.pipeline data/legacy_crm.csv data/web_signups.jsonl out/

The lesson is the "Week 8: Messy data" tab in the curriculum doc.
