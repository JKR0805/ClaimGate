from claimgate.data.cord import has_sub, to_receipt


def test_menu_as_object_and_list() -> None:
    one = {"nm": "Kopi", "cnt": "1 x", "price": "10.000"}
    assert to_receipt({"menu": one}) == to_receipt({"menu": [one]})
    assert to_receipt({"menu": one}).items[0].count == "1 x"


def test_list_values() -> None:
    r = to_receipt({
        "menu": {"nm": ["Es", "Teh"], "price": ["1.000", "2.000"]},
        "total": {"total_price": ["9.000", "8.000"]},
    })
    assert r.items[0].name == "Es Teh" and r.items[0].price == "2.000" and r.total == "8.000"


def test_list_sub_total_merges_in_order() -> None:
    r = to_receipt({"sub_total": [{"subtotal_price": "1", "tax_price": "2"},
                                  {"subtotal_price": "3"}]})
    assert (r.subtotal, r.tax) == ("3", "2")


def test_missing_groups_and_ignored_sub() -> None:
    assert to_receipt({}).total is None
    parsed = {"menu": {"nm": "Kopi", "price": "1", "sub": {"nm": "Gula", "price": "5"}}}
    assert has_sub(parsed) and len(to_receipt(parsed).items) == 1
