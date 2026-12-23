import pytest

from brightline.er import (
    Record,
    blocking_keys,
    candidate_pairs,
    evaluate,
    normalise_name,
    normalise_phone,
    normalise_zip,
    resolve,
)
from brightline.sample import make_accounts


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("Oak Plumbing, L.L.C.", "oak plumbing"),
        ("OAK PLUMBING INCORPORATED", "oak plumbing"),
        ("Granite Roofing & Sons", "granite roofing and sons"),
        ("The Lone Star Bakery Co.", "the lone star bakery"),
    ],
)
def test_normalise_name(raw, clean):
    assert normalise_name(raw) == clean


def test_normalise_phone_and_zip():
    assert normalise_phone("+1 (214) 555-0101") == "2145550101"
    assert normalise_phone("555-0101") == ""
    assert normalise_zip("75201-1234") == "75201"
    assert normalise_zip("") == ""


def test_blocking_keys_skip_missing_values():
    keys = blocking_keys(Record("x", "oak plumbing", "", ""))
    assert keys == {"name:oak:plu"}


@pytest.fixture(scope="module")
def data():
    crm, billing, truth = make_accounts()
    left = [Record.from_raw(r["crm_id"], r) for r in crm]
    right = [Record.from_raw(r["billing_id"], r) for r in billing]
    return left, right, truth


def test_blocking_keeps_true_pairs_and_drops_almost_everything_else(data):
    left, right, truth = data
    pairs = candidate_pairs(left, right)
    assert len(pairs & truth) / len(truth) >= 0.99  # pair completeness
    assert len(pairs) / (len(left) * len(right)) < 0.02  # compared < 2% of all pairs


def test_resolution_quality(data):
    left, right, truth = data
    decision = resolve(left, right)
    scores = evaluate(set(decision.matches.items()), truth)
    assert scores["precision"] >= 0.99
    assert scores["recall"] >= 0.98


def test_matches_are_one_to_one(data):
    left, right, _ = data
    matches = resolve(left, right).matches
    assert len(set(matches.values())) == len(matches)


def test_evaluate_counts():
    truth = {("a", "1"), ("b", "2")}
    assert evaluate({("a", "1"), ("c", "3")}, truth) == {"precision": 0.5, "recall": 0.5, "f1": 0.5}
    assert evaluate(set(), truth)["f1"] == 0.0
