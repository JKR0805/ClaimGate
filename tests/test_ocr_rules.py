from PIL import Image

from claimgate.extract.ocr_rules import Line, flatten, group_words, parse_lines


def lines(*texts: str) -> list[Line]:
    return [Line(t, i / len(texts)) for i, t in enumerate(texts)]


def test_a_whole_receipt() -> None:
    r = parse_lines(lines(
        "TOKO MAJU", "2 Nasi Goreng 25.000 50.000", "1 x Es Teh 5,000 |", "Sub Total 55.000",
        "PB1 10% 5.500", "Total Item 3", "TOTAL Rp 60.500", "Tunai 100.000", "Kembali 39.500",
    ))
    assert [(i.name, i.count, i.price) for i in r.items] == [
        ("Nasi Goreng", "2", "50.000"), ("Es Teh", "1", "5,000")]
    assert (r.subtotal, r.tax, r.total) == ("55.000", "5.500", "Rp 60.500")
    assert (r.cash, r.change, r.service) == ("100.000", "39.500", None)


def test_last_keyword_line_wins_and_items_stop_at_the_total() -> None:
    r = parse_lines(lines("Kopi 9000", "TOTAL 9.000", "GRAND TOTAL 9.900", "Poin 1.200"))
    assert r.total == "9.900" and [i.price for i in r.items] == ["9000"]


def test_no_total_line_uses_the_largest_amount_in_the_lower_half() -> None:
    r = parse_lines(lines("Meja 99.000", "Kopi 8.000", "x 12.000", "10.000"))
    assert r.total == "12.000"
    assert parse_lines(lines("Kopi", "noise 7")).total is None


def test_small_numbers_and_lines_without_a_name_are_not_items() -> None:
    assert parse_lines(lines("Kopi 2", "== 12.000", "Total 5.000")).items == []


def test_spaces_inside_an_amount() -> None:
    assert parse_lines(lines("CASH 10 ,000")).cash == "10,000"


def test_words_become_lines_from_top_to_bottom() -> None:
    data = {
        "text": ["10.000", "Kopi", "TOTAL", "", "?"], "conf": [90, 80, 95, -1, 5],
        "block_num": [2, 2, 1, 1, 1], "par_num": [1] * 5, "line_num": [1, 1, 1, 1, 1],
        "left": [200, 10, 10, 0, 50], "top": [22, 20, 80, 0, 81],
    }
    assert group_words(data, 100) == [Line("Kopi 10.000", 0.2), Line("TOTAL", 0.8)]


def test_flatten_handles_odd_shapes() -> None:
    assert flatten(Image.new("RGB", (3, 400), "white")).size[1] == 2600
