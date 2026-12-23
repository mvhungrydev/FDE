import pytest

from docex.grounding import found_in, ungrounded_fields
from docex.schemas import DamageClaim
from tests.fakeapi import label_for

DOCS = label_for.__globals__["LABELS"].parent / "docs"


@pytest.mark.parametrize(
    ("value", "text", "expected"),
    [
        ("SF-240133", "B0L N0: SF-240133", True),
        ("SH-0007147", "shipment sh-0007147 was", True),
        ("SH-0007148", "shipment SH-0007147 was", False),
        (1240.5, "We are claiming $1,240.50 for", True),
        (385, "Reclamamos 385 dólares", True),
        (999, "Reclamamos 385 dólares", False),
        (None, "anything", True),
    ],
)
def test_found_in(value, text, expected):
    assert found_in(value, text) is expected


def test_invented_shipment_id_is_caught():
    text = (DOCS / "claim-05.txt").read_text()
    invented = DamageClaim.model_validate(
        {**label_for("claim-05")["expected"], "shipment_id": "SH-0001234"}
    )
    assert ungrounded_fields("claim", invented, text) == ["shipment_id=SH-0001234"]


def test_a_wrong_but_present_id_is_not_caught():
    # claim-04 mentions SH-0003318 (an old, solved issue) and SH-0005521 (the claim).
    text = (DOCS / "claim-04.txt").read_text()
    wrong = DamageClaim.model_validate(
        {**label_for("claim-04")["expected"], "shipment_id": "SH-0003318"}
    )
    assert ungrounded_fields("claim", wrong, text) == []  # only evals catch this one
