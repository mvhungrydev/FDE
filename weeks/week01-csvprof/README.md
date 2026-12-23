# Week 1 starter pack: csvprof

starter/    Your project. Copy it into a new Git repo and work through the stages.
solutions/  Worked answers. Only open one after you have tried that stage and read the hints.

Quick start (Mac or WSL):

    cp -r starter ~/code/csvprof && cd ~/code/csvprof
    git init && uv sync
    uv run pytest            # 49 tests fail at first: that's your to-do list

Run one stage's tests at a time, for example:

    uv run pytest tests/test_reader.py -k encoding

The lesson for this week is the "Week 1: Toolchain" tab in the curriculum doc.
