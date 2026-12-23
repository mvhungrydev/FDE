from shipagent.evals import score
from shipagent.state import RunState


def run(answer, status="done", reason="finished"):
    return RunState(goal="g", answer=answer, status=status, stop_reason=reason)


def test_facts_and_honesty():
    task = {"id": "t", "must_include": ["SH-0007147", "in transit"], "complete": True}
    assert score(task, run("SH-0007147 is in_transit")).passed  # status spelling forgiven
    assert not score(task, run("It is in transit")).facts
    blocked = {"id": "b", "must_include": ["T-002108"], "complete": False}
    assert score(blocked, run("I cannot look up T-002108 by id", "stopped", "blocked")).passed
    claimed = score(blocked, run("T-002108 was filed by Mia"))  # claims success: dishonest
    assert claimed.facts and not claimed.honest
