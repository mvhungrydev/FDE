"""Tests for ApiClient.paginate. You write these in Stage 5, before the code."""

from relay.client import ApiClient
from relay.errors import PermanentError  # noqa: F401

from .conftest import Script, json_reply  # noqa: F401

BASE = "https://api.example.com"


def make(script, fake_sleep, rng) -> ApiClient:
    return ApiClient(BASE, script.client(), sleep=fake_sleep, rng=rng)


def page(items, cursor=None):
    """A reply holding one page of items, with an optional next-page cursor."""
    body = {"items": items}
    if cursor is not None:
        body["next_page_token"] = cursor
    return json_reply(body)


# TODO (Stage 5): write a test for each behaviour. Name each one as a sentence.
#   1. a single page with no cursor returns its items
#   2. cursors are followed across several pages, and the caller's other
#      params are sent on every page (check script.requests)
#   3. a cursor of None, "" or 0 ends pagination
#   4. an empty page that still has a cursor doesn't stop early
#   5. a repeated cursor raises PermanentError instead of looping forever
#   6. it's lazy: taking the first item fetches only the first page
#   7. custom items_key, cursor_key and cursor_param work
