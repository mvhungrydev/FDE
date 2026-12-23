import json

import pytest
from anthropic import transform_schema
from pydantic import ValidationError

from docex.schemas import SCHEMAS, BillOfLading, DamageClaim, review_reasons
from tests.fakeapi import LABELS, label_for


def test_every_label_is_valid_except_the_broken_document():
    for path in sorted(LABELS.glob("*.json")):
        label = json.loads(path.read_text())
        if path.stem == "bol-06":
            with pytest.raises(ValidationError, match="1,770.0 lb"):
                SCHEMAS["bol"].model_validate(label["expected"])
        else:
            SCHEMAS[label["kind"]].model_validate(label["expected"])


def test_cross_field_rules():
    good = label_for("bol-01")["expected"]
    with pytest.raises(ValidationError, match="pieces add up to 5"):
        BillOfLading.model_validate({**good, "total_pieces": 6})
    hazmat_line = {**good["items"][0], "hazmat": True, "un_number": None}
    with pytest.raises(ValidationError, match="UN number"):
        BillOfLading.model_validate(
            {**good, "hazmat": True, "items": [hazmat_line, good["items"][1]]}
        )
    with pytest.raises(ValidationError, match="hazmat must be true"):
        BillOfLading.model_validate({**good, "hazmat": True})


def test_patterns_and_ranges_are_checked_locally():
    claim = label_for("claim-01")["expected"]
    with pytest.raises(ValidationError):
        DamageClaim.model_validate({**claim, "shipment_id": "7147"})
    with pytest.raises(ValidationError):
        DamageClaim.model_validate({**claim, "claimed_amount_usd": -5})


def count_limits(schema: dict) -> tuple[int, int]:
    optional = unions = 0

    def walk(node):
        nonlocal optional, unions
        if isinstance(node, dict):
            if "properties" in node:
                optional += len(set(node["properties"]) - set(node.get("required", [])))
                assert node.get("additionalProperties") is False
            unions += "anyOf" in node
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    return optional, unions


@pytest.mark.parametrize("kind", ["bol", "claim"])
def test_schemas_fit_the_api_limits(kind):
    schema = transform_schema(SCHEMAS[kind])
    optional, unions = count_limits(schema)
    assert optional <= 24 and unions <= 16
    text = json.dumps(schema)
    for unsupported in ('"minimum"', '"maxLength"', '"minLength"', '"exclusiveMinimum"'):
        assert unsupported not in text  # the SDK moved them into descriptions


def test_review_reasons():
    claim = DamageClaim.model_validate(label_for("claim-05")["expected"])
    assert review_reasons("claim", claim) == ["no shipment id: ask the customer"]
    bol = BillOfLading.model_validate(label_for("bol-04")["expected"])
    assert "hazmat" in review_reasons("bol", bol)[0]
