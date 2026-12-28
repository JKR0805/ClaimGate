import pytest

from claimgate.normalize.money import normalize_money


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("75,000", 75000), ("25.000,00", 25000), ("40,000.", 40000), ("@12.000", 12000),
        ("Rp 25.000", 25000), ("(5.000)", -5000), ("1.250.000", 1250000), ("5.00", 500),
        ("", None), (None, None), ("abc", None), ("0", 0),
        ("-5.000", -5000), ("Rp. -5.000", -5000), ("Rp.25.000", 25000), ("1,250,000.00", 1250000),
    ],
)
def test_money(raw: str | None, expected: int | None) -> None:
    assert normalize_money(raw) == expected
