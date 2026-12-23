import json

import pytest

from triage.pipeline import decide
from triage.policy import APPROVAL_LIMIT, credit_for, requires_approval
from triage.prompts import load, lock_problems, write_lock


@pytest.mark.parametrize(
    "days, charge, credit",
    [
        (0, 1000, 0.0),
        (2, 1000, 0.0),
        (3, 1000, 100.0),
        (5, 1234.56, 123.46),
        (6, 1000, 250.0),
        (30, 99.99, 25.0),
    ],
)
def test_credit_table(days, charge, credit):
    assert credit_for(days, charge) == credit


def test_approval_rules():
    assert requires_approval({"type": "reroute"})
    assert requires_approval({"type": "credit", "amount": APPROVAL_LIMIT + 0.01})
    assert not requires_approval({"type": "credit", "amount": APPROVAL_LIMIT})
    assert not requires_approval({"type": "escalate", "team": "claims"})
    assert not requires_approval({"type": "none"})


SHIP = {
    "shipment_id": "SH-0000001",
    "status": "delivered",
    "promised_date": "2026-11-01",
    "delivered_at": "2026-11-05T10:00:00",
}


def test_decide():
    assert decide("late", SHIP, 500.0, False) == {"type": "credit", "amount": 50.0}
    on_time = SHIP | {"delivered_at": "2026-11-01T09:00:00"}
    assert decide("late", on_time, 500.0, False) == {"type": "none"}
    assert decide("address", SHIP, None, False) == {"type": "none"}
    assert decide("address", SHIP | {"status": "in_transit"}, None, False) == {"type": "reroute"}
    assert decide("damage", None, None, False) == {"type": "escalate", "team": "claims"}
    assert decide("tracking", None, None, False) == {"type": "none"}
    assert decide("late", None, None, False) == {"type": "escalate", "team": "review"}
    assert decide("late", SHIP, 500.0, True) == {"type": "escalate", "team": "review"}
    assert decide("other", SHIP, 500.0, False) == {"type": "escalate", "team": "review"}


def test_shipped_prompts_match_the_lock():
    assert lock_problems() == []


def test_lock_catches_silent_edits_and_unlocked_bumps(tmp_path):
    (tmp_path / "draft.md").write_text("---\nname: draft\nversion: 1\n---\nBe brief.\n")
    write_lock(tmp_path)
    assert lock_problems(tmp_path) == []
    assert load("draft", tmp_path).id.startswith("draft@v1+")
    (tmp_path / "draft.md").write_text("---\nname: draft\nversion: 1\n---\nBe very brief.\n")
    assert lock_problems(tmp_path) == ["draft v1 changed without a version bump"]
    (tmp_path / "draft.md").write_text("---\nname: draft\nversion: 2\n---\nBe very brief.\n")
    assert "v2 but LOCK.json says v1" in lock_problems(tmp_path)[0]
    (tmp_path / "new.md").write_text("---\nname: new\nversion: 1\n---\nx\n")
    assert "new is not in LOCK.json" in lock_problems(tmp_path)
    write_lock(tmp_path)
    assert lock_problems(tmp_path) == []
    assert json.loads((tmp_path / "LOCK.json").read_text())["draft"]["version"] == 2
