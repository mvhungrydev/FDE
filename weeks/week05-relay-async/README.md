# Week 5 starter pack: relay goes async

overlay/    Copy on top of your Week 4 relay repo:
              src/relay/ratelimit.py   TokenBucket (TODOs)
              src/relay/jobs.py        run_all worker pool (TODOs)
              src/relay/aio.py         AsyncApiClient (TODOs)
              src/relay/__init__.py    exports the new names (replaces yours)
              tests/                   tests for all three
              scripts/flaky_server.py  adds a rate-limited /v1/public/customers/<id>
              examples/fetch_parallel.py   compares four ways of fetching
solutions/  Worked answers for the three modules.

Apply it on a fresh branch:

    cd ~/code/relay
    git switch main && git pull && git switch -c stage-0-week5-pack
    cp -r /path/to/week05-relay-async/overlay/. .
    uv run pytest -q | tail -1      # 23 failing: this week's to-do list
    git add . && git commit -m "chore: add week 5 starter files"

The lesson is the "Week 5: Concurrency" tab in the curriculum doc.
