from claimgate.normalize.text import normalize, normalize_count, tokens


def test_normalize() -> None:
    assert normalize("  *Nasi   GORENG.. ") == "nasi goreng"
    assert normalize("Ｅｓ Teh") == "es teh"


def test_tokens() -> None:
    assert tokens("Ice-Tea (L) x_2") == ["ice", "tea", "l", "x", "2"]


def test_count() -> None:
    assert normalize_count("2 x") == "2"
    assert normalize_count("x") is None
    assert normalize_count(None) is None
