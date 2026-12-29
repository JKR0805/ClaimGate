import json

import pytest

from claimgate.extract.small import split_tokens
from claimgate.route.confidence import field_probs, score, value_spans
from claimgate.schema import Extraction, LineItem, Receipt

RAW = r'{"items":[{"name":"Kopi \"L\"","price":"25.000"}],"total":"25,000"}'
TOKENS = [
    ('{"items":[{"name":"', 0.9), ("Kopi", 0.8), (r' \"', 0.6), ("L", 0.7), (r'\"', 0.95),
    ('","', 0.85), ('price":"', 0.1), ("25", 0.99), (".0", 0.5), ("00", 0.98), ('"}],"', 0.97),
    ('total":"', 0.2), ("25", 0.96), (",", 0.94), ("000", 0.93), ('"}', 0.92),
]


def test_values_map_to_their_tokens() -> None:
    found = field_probs(TOKENS, RAW)
    assert found == {
        "items[0].name": 0.6, "items[0].name#first": 0.8,    # an escaped quote does not end it
        "items[0].price": 0.5, "items[0].price#first": 0.99,  # a number split over tokens
        "total": 0.92, "total#first": 0.96,
    }


def test_doubt_about_the_end_of_a_name_counts() -> None:
    raw = '{"total":"5"}'
    assert field_probs([('{"total":"', 1.0), ("5", 0.9), ('"}', 0.3)], raw)["total"] == 0.3


def test_tokens_that_do_not_add_up_give_nothing() -> None:
    assert field_probs(TOKENS[1:], RAW) == {} and field_probs([], RAW) == {}


@pytest.mark.parametrize("raw", [
    '```json\n{"items": {"name": "Teh", "price": 25.000}, "total": 25.000, "tax": null}\n```',
    '{"total": "9", "items": [{"name": "A", "price": "1"}, {"name": "B"}], '
    + '"items": [{"name": "Teh", "price": "25.000"}], "total": "25.000"}',
    '{ "a" : [ ] , "items" : [ { "name" : "Teh" , "price" : "25.000" } ] , "total" : "25.000" }',
])
def test_spans_follow_the_parser(raw: str) -> None:
    shown = {p: raw[s.start:s.end].rstrip('"') for p, s in value_spans(raw).items()}
    assert shown == {"items[0].name": "Teh", "items[0].price": "25.000", "total": "25.000"}


@pytest.mark.parametrize("raw", ["", "no json", '{"total": "5', '{"a" 1}', "{", '{"a":}'])
def test_broken_text_has_no_values(raw: str) -> None:
    assert "total" not in value_spans(raw)


def test_characters_of_several_tokens() -> None:
    raw = '{"total":"é茶"}'
    data = raw.encode()
    ids = list(data)  # one token per byte

    def decode(some: list[int]) -> str:
        return bytes(some).decode("utf-8", errors="replace")

    probs = [1.0] * len(ids)
    probs[data.index("茶".encode())] = 0.4  # the first byte, which has no text of its own
    tokens = split_tokens(ids, probs, decode)
    assert "".join(t.text for t in tokens) == raw and len(tokens) == len(ids)
    assert field_probs(tokens, raw)["total"] == 0.4


def extraction(probs: dict[str, float], receipt: Receipt | None) -> Extraction:
    return Extraction(receipt_id="r", image_sha256="", method="m", raw="", receipt=receipt,
                      failure="none", field_probs=probs)


def test_score() -> None:
    receipt = Receipt(items=[LineItem(name="A", price="1"), LineItem(name="B")], total="1", tax="0")
    probs = {"total": 0.9, "items[0].name": 0.8, "items[0].price": 0.7, "items[1].name": 0.6,
             "tax": 0.1}
    probs |= {f"{k}#first": v + 0.05 for k, v in probs.items()}
    assert score(extraction(probs, receipt)) == 0.6  # tax does not count
    assert score(extraction(probs, receipt), "first") == pytest.approx(0.65)
    assert score(extraction({}, receipt)) == 0
    del probs["items[0].price"]
    assert score(extraction(probs, receipt)) == 0  # a value nobody can vouch for
    assert score(extraction(probs, receipt.model_copy(update={"total": None}))) == 0
    assert score(extraction(probs, None)) == 0


def test_real_shape_round_trips() -> None:
    raw = json.dumps({"items": [{"name": "Nasi", "price": "1.000"}] * 3, "total": "3.000"})
    found = field_probs([(c, 0.5) for c in raw], raw)
    assert {"items[2].price", "total"} <= set(found)
