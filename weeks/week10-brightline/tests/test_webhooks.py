import json

import pytest

from brightline.webhooks import Inbox, SignatureError, process_pending, sign, verify

SECRET = b"whsec_current"
OLD = b"whsec_previous"
NOW = 1_767_225_600
BODY = json.dumps({"id": "evt_1", "type": "customer.updated", "data": {}}).encode()


def test_genuine_delivery_verifies():
    assert verify([SECRET], sign(SECRET, NOW, BODY), BODY, now=NOW) == NOW


def test_tampered_body_is_rejected():
    header = sign(SECRET, NOW, BODY)
    with pytest.raises(SignatureError):
        verify([SECRET], header, BODY.replace(b"evt_1", b"evt_2"), now=NOW)


def test_wrong_secret_is_rejected():
    with pytest.raises(SignatureError):
        verify([SECRET], sign(b"attacker", NOW, BODY), BODY, now=NOW)


@pytest.mark.parametrize("age", [301, -301, 86_400])
def test_replayed_or_future_deliveries_are_rejected(age):
    header = sign(SECRET, NOW - age, BODY)
    with pytest.raises(SignatureError, match="tolerance"):
        verify([SECRET], header, BODY, now=NOW)


def test_delivery_within_tolerance_is_fine():
    assert verify([SECRET], sign(SECRET, NOW - 299, BODY), BODY, now=NOW) == NOW - 299


def test_rotation_accepts_either_secret():
    old_header = sign(OLD, NOW, BODY)
    both = old_header + "," + sign(SECRET, NOW, BODY).split(",")[1]
    assert verify([SECRET, OLD], old_header, BODY, now=NOW) == NOW
    assert verify([SECRET], both, BODY, now=NOW) == NOW


@pytest.mark.parametrize("header", ["", "v1=abc", "t=soon,v1=abc", f"t={NOW}"])
def test_malformed_headers_are_rejected(header):
    with pytest.raises(SignatureError):
        verify([SECRET], header, BODY, now=NOW)


def test_inbox_accepts_each_event_once():
    inbox = Inbox()
    event = {"id": "evt_9", "type": "customer.created", "data": {"x": 1}}
    assert inbox.accept(event) is True
    assert inbox.accept(event) is False
    assert inbox.accept({**event, "data": {"x": 2}}) is False  # same id = same event
    assert inbox.pending() == [event]


def test_inbox_rejects_events_without_ids():
    with pytest.raises(ValueError):
        Inbox().accept({"type": "customer.created"})


def test_failures_are_retried_then_parked():
    inbox = Inbox()
    inbox.accept({"id": "good", "type": "t"})
    inbox.accept({"id": "bad", "type": "t"})

    def handler(event):
        if event["id"] == "bad":
            raise RuntimeError("downstream timeout")

    assert process_pending(inbox, handler) == {"done": 1, "errors": 1}
    assert inbox.status("good") == ("done", 1)
    assert inbox.status("bad") == ("pending", 1)
    for _ in range(Inbox.MAX_ATTEMPTS - 1):
        process_pending(inbox, handler)
    assert inbox.status("bad") == ("failed", Inbox.MAX_ATTEMPTS)
    assert inbox.pending() == []
