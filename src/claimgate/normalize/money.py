"""Rupiah amounts as printed on receipts."""

import re

_CENTS = re.compile(r"^(.*\d)[.,]00$")


def normalize_money(s: str | None) -> int | None:
    """Whole rupiah, or None when there is no digit.

    Known limit: "5.00" becomes 500, because one separator is read as a thousands mark.
    """
    if s is None or not re.search(r"[0-9]", s):
        return None
    bracketed = re.search(r"\([^()]*[0-9][^()]*\)", s) is not None
    kept = re.sub(r"[^0-9.,\-]", "", s)
    negative = bracketed or kept.lstrip(".,").startswith("-")
    kept = kept.replace("-", "").strip(".,")
    match = _CENTS.match(kept)
    if match and re.search(r"[.,]", match.group(1)):
        kept = kept[:-3]
    value = int(re.sub(r"[.,]", "", kept))
    return -value if negative else value
