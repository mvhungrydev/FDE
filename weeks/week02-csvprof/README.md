# Week 2 starter pack: csvprof gets real data models

overlay/    Files to copy on top of your Week 1 csvprof repo:
              - new modules with TODOs: models.py, checks.py, config.py, records.py
              - new tests, plus updated test_profile.py and test_cli.py
              - csvprof.example.toml, a sample settings file
solutions/  Worked answers for every module, including the changed profile.py
            and cli.py. Only open one after trying that stage and reading the hints.

Apply it (Mac or WSL), on a fresh branch:

    cd ~/code/csvprof
    git switch main && git pull
    git switch -c stage-0-week2-pack
    cp -r /path/to/week02-csvprof/overlay/. .
    uv add pydantic
    uv run pytest -q | tail -1      # 81 failing: your Week 2 to-do list
    git add . && git commit -m "chore: add week 2 starter files"

The lesson is the "Week 2: Data models" tab in the curriculum doc.
