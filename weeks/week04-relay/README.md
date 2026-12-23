# Week 4 starter pack: relay, a client for unreliable APIs

starter/    A NEW project (not csvprof). Copy it into a new repo called relay.
            Ruff, pre-commit, coverage and CI are already set up: you know how now.
            scripts/flaky_server.py   a deliberately unreliable API to test against
            examples/fetch_customers.py   uses relay against that server
solutions/  Worked answers, including the paginate tests you write in Stage 5.

Quick start (Mac or WSL):

    cp -r starter ~/code/relay && cd ~/code/relay
    git init && uv sync && uv run pre-commit install
    uv run pytest -q | tail -1      # 45 failing: your to-do list
    git add . && git commit -m "chore: starter project from week 4 pack"

Create a public GitHub repo called relay, push, and protect main as in Week 3.

The lesson is the "Week 4: APIs" tab in the curriculum doc.
