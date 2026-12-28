import pytest

from claimgate.extract.parse import parse_receipt


def test_fences_prose_and_numbers() -> None:
    raw = 'Here you go:\n```json\n{"total": 25.000, "tax": 5, "items": []}\n```\nDone.'
    receipt, failure = parse_receipt(raw)
    assert failure == "none" and receipt is not None
    assert receipt.total == "25.000" and receipt.tax == "5"


def test_single_item_unknown_keys_and_blank() -> None:
    receipt, failure = parse_receipt(
        '{"items": {"name": "Kopi", "price": 10000, "unit": 1}, "shop": "X", "tax": ""}'
    )
    assert failure == "none" and receipt is not None
    assert receipt.items[0].price == "10000" and receipt.tax is None


@pytest.mark.parametrize(
    ("raw", "failure"),
    [("  ", "empty"), ("no json", "invalid_json"), ('{"total": ', "invalid_json"),
     ('{"total": "1"', "invalid_json"), ('{"a": }', "invalid_json"),
     ('{"items": ["Kopi"]}', "schema"), ('{"items": [{"price": "1"}]}', "schema"),
     ('{"total": {"a": 1}}', "schema"), ('{"items": "Kopi"}', "schema")],
)
def test_failures(raw: str, failure: str) -> None:
    assert parse_receipt(raw) == (None, failure)
