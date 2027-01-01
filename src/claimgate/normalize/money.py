"""Rupiah amounts as printed on receipts."""

import re

_DECIMALS = re.compile(r"^(.*\d)[.,]\d{1,2}$")


def normalize_money(s: str | None) -> int | None:
    """Whole rupiah, or None when there is no digit.

    A thousands group has three digits, so one or two digits at the end are decimals and are
    dropped. In policy-v1, "165000.00" became 16,500,000. A reading that lost a digit, such as
    "72.00" for 72.000, comes out too low, which sends the claim to a person.
    """
    if s is None or not re.search(r"[0-9]", s):
        return None
    bracketed = re.search(r"\([^()]*[0-9][^()]*\)", s) is not None
    kept = re.sub(r"[^0-9.,\-]", "", s)
    negative = bracketed or kept.lstrip(".,").startswith("-")
    kept = kept.replace("-", "").strip(".,")
    if match := _DECIMALS.match(kept):
        kept = match.group(1)
    value = int(re.sub(r"[.,]", "", kept))
    return -value if negative else value
