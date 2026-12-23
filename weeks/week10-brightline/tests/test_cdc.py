import random

import pytest

from brightline.cdc import Change, Replica


def history():
    """Snapshot of two rows, then a stream of changes, in true lsn order."""
    return [
        {"op": "r", "lsn": 100, "before": None, "after": {"id": "WO-1", "status": "open"}},
        {"op": "r", "lsn": 100, "before": None, "after": {"id": "WO-2", "status": "open"}},
        {
            "op": "u",
            "lsn": 101,
            "before": {"id": "WO-1"},
            "after": {"id": "WO-1", "status": "assigned"},
        },
        {"op": "c", "lsn": 102, "before": None, "after": {"id": "WO-3", "status": "open"}},
        {
            "op": "u",
            "lsn": 103,
            "before": {"id": "WO-2"},
            "after": {"id": "WO-2", "status": "assigned"},
        },
        {"op": "d", "lsn": 104, "before": {"id": "WO-2", "status": "assigned"}, "after": None},
        {
            "op": "u",
            "lsn": 105,
            "before": {"id": "WO-1"},
            "after": {"id": "WO-1", "status": "closed"},
        },
    ]


EXPECTED = {"WO-1": {"id": "WO-1", "status": "closed"}, "WO-3": {"id": "WO-3", "status": "open"}}


def test_in_order_stream_builds_the_right_state():
    replica = Replica()
    assert replica.apply_all(history()) == {"applied": 7, "skipped": 0}
    assert replica.live() == EXPECTED
    assert replica.checkpoint == 105


def test_duplicates_change_nothing():
    replica = Replica()
    replica.apply_all(history())
    assert replica.apply_all(history()) == {"applied": 0, "skipped": 7}
    assert replica.live() == EXPECTED


def test_a_stale_update_after_a_delete_does_not_resurrect_the_row():
    replica = Replica()
    events = history()
    late = events.pop(4)  # WO-2's update (lsn 103) arrives after its delete (lsn 104)
    replica.apply_all(events)
    assert replica.apply(Change.from_event(late)) is False
    assert "WO-2" not in replica.live()


@pytest.mark.parametrize("seed", range(25))
def test_any_delivery_order_with_duplicates_converges(seed):
    rng = random.Random(seed)
    events = history() + rng.sample(history(), 3)
    rng.shuffle(events)
    replica = Replica()
    replica.apply_all(events)
    assert replica.live() == EXPECTED


def test_bad_events_are_refused():
    with pytest.raises(ValueError):
        Change.from_event({"op": "x", "lsn": 1, "after": {"id": "a"}})
    with pytest.raises(ValueError):
        Change.from_event({"op": "d", "lsn": 1, "before": None, "after": None})
