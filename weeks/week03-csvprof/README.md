# Week 3 starter pack: testing like you mean it

This week the roles flip: the pack gives you code, and you write the tests.

overlay/src/csvprof/
  numbers.py    parses "1,250.50", "1.250,50", "(45.00)"... CONTAINS BUGS
  notify.py     posts a summary to a chat webhook...        CONTAINS BUGS
  freshness.py  FutureDateCheck: a stub you build test-first
                (5 bugs in total across numbers.py and notify.py)

There are NO new tests in the overlay. Writing them is the work.

solutions/  Reference tests, fixed modules, the CI workflow and pyproject.toml.
            It also updates tests/test_cli.py: the version test now reads the installed
            version, because this week's pyproject.toml bumps csvprof to 0.3.0.
            Open only after you have hunted for each bug yourself.

Apply it on a fresh branch:

    cd ~/code/csvprof
    git switch main && git pull && git switch -c stage-0-week3-pack
    cp -r /path/to/week03-csvprof/overlay/. .
    uv add httpx
    uv add --dev pytest-cov hypothesis
    uv run pytest -q          # your Week 2 tests should all still pass
    git add . && git commit -m "chore: add week 3 starter files"

The lesson is the "Week 3: Testing" tab in the curriculum doc.
