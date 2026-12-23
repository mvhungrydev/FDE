"""Tests for ApiClient.paginate. In the starter pack you write these yourself (Stage 5)."""

import pytest

from relay.client import ApiClient
from relay.errors import PermanentError

from .conftest import Script, json_reply

BASE = "https://api.example.com"


def make(script, fake_sleep, rng) -> ApiClient:
    return ApiClient(BASE, script.client(), sleep=fake_sleep, rng=rng)


def page(items, cursor=None):
    body = {"items": items}
    if cursor is not None:
        body["next_page_token"] = cursor
    return json_reply(body)


def test_single_page(fake_sleep, rng):
    script = Script(page([1, 2]))
    assert list(make(script, fake_sleep, rng).paginate("things")) == [1, 2]


def test_follows_cursors_and_keeps_other_params(fake_sleep, rng):
    script = Script(page([1, 2], "c2"), page([3], "c3"), page([4]))
    items = list(make(script, fake_sleep, rng).paginate("things", {"status": "active"}))
    assert items == [1, 2, 3, 4]
    params = [dict(r.url.params) for r in script.requests]
    assert params == [
        {"status": "active"},
        {"status": "active", "page_token": "c2"},
        {"status": "active", "page_token": "c3"},
    ]


@pytest.mark.parametrize("last_cursor", [None, "", 0])
def test_empty_or_missing_cursor_ends(last_cursor, fake_sleep, rng):
    body = {"items": [1], "next_page_token": last_cursor}
    script = Script(json_reply(body))
    assert list(make(script, fake_sleep, rng).paginate("things")) == [1]


def test_empty_page_with_cursor_keeps_going(fake_sleep, rng):
    script = Script(page([], "c2"), page([1]))
    assert list(make(script, fake_sleep, rng).paginate("things")) == [1]


def test_repeated_cursor_is_an_error_not_an_endless_loop(fake_sleep, rng):
    script = Script(page([1], "same"), page([2], "same"))
    with pytest.raises(PermanentError):
        list(make(script, fake_sleep, rng).paginate("things"))


def test_is_lazy(fake_sleep, rng):
    script = Script(page([1, 2], "c2"), page([3]))
    items = make(script, fake_sleep, rng).paginate("things")
    assert next(items) == 1
    assert len(script.requests) == 1  # page 2 not fetched until needed


def test_custom_keys(fake_sleep, rng):
    script = Script(json_reply({"data": [1], "next": "p2"}), json_reply({"data": [2]}))
    client = make(script, fake_sleep, rng)
    items = list(client.paginate("x", items_key="data", cursor_key="next", cursor_param="after"))
    assert items == [1, 2]
    assert script.requests[1].url.params["after"] == "p2"
