# Week 7 starter pack: sqlgym

starter/    A NEW repo called sqlgym.
              compose.yaml        PostgreSQL 16, set to UTC
              sql/schema.sql      the ShipFast schema
              data/*.csv.gz       the dataset (same for everyone, so answers match)
              problems/01-20      write one query per file; the header says what to return
              problems/21         a performance task: make a query 10x faster
              answers/            the answer key the grader compares against (no peeking)
              src/sqlgym/repo.py  Stage 6: querying from Python (TODOs)
solutions/  Reference queries for every problem, and repo.py.

Quick start (Mac or WSL, Docker Desktop running):

    cp -r starter ~/code/sqlgym && cd ~/code/sqlgym
    git init && uv sync
    docker compose up -d                  # Postgres on localhost:5432
    uv run python -m sqlgym.load          # schema + data + 1,000,000 events, a few seconds
    uv run pytest -q | tail -1            # 25 failing: your to-do list
    uv run pytest -k 07                   # grade one problem

Explore with psql:  docker compose exec db psql -U sqlgym
The lesson is the "Week 7: SQL" tab in the curriculum doc.
