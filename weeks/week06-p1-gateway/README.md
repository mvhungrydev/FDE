# Week 6 starter pack: P1, the Integration Gateway

starter/    A NEW repo called gateway: a FastAPI service in front of
              - mocks/crm_server.py: the flaky, OAuth-protected CRM from Weeks 4-5
              - api.weather.gov: the real US National Weather Service
            It installs your relay library straight from your GitHub
            (pyproject.toml: [tool.uv.sources] relay = { git = ..., tag = "v0.2.0" }).
            Dockerfile, compose.yaml, CI, Ruff and pre-commit are included.
solutions/  Worked answers for every module in src/gateway/.

Quick start (Mac or WSL), once relay v0.2.0 is tagged and pushed:

    cp -r starter ~/code/gateway && cd ~/code/gateway
    git init && uv sync && uv run pre-commit install
    uv run pytest -q | tail -1      # 31 failing: your to-do list
    git add . && git commit -m "chore: starter project from week 6 pack"

If your relay repo has a different name or tag, change [tool.uv.sources] first.

The lesson is the "Week 6: P1 Gateway" tab in the curriculum doc.
