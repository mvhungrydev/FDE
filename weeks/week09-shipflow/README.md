# Week 9 starter pack: shipflow

starter/    A NEW repo called shipflow.
              landing/                 14 daily order files + customers.csv (the "source")
              src/shipflow/ingest.py   idempotent loader into DuckDB (TODO: load_day)
              transform/               a dbt project: staging -> marts, with tests (TODOs)
              src/shipflow/definitions.py   Dagster assets, jobs (TODO: schedule + sensor)
              tests/                   ingest, end-to-end pipeline and Dagster tests
solutions/  Worked answers for every TODO.

Quick start (Mac or WSL):

    cp -r starter ~/code/shipflow && cd ~/code/shipflow
    git init && uv sync
    export DO_NOT_TRACK=1                      # no dbt telemetry
    uv run pytest -q | tail -1                 # 10 failing: your to-do list

Once tests pass:
    uv run dbt build --project-dir transform --profiles-dir transform
    uv run dagster dev -m shipflow.definitions     # then http://localhost:3000

The lesson is the "Week 9: Pipelines" tab in the curriculum doc.
