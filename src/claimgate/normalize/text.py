"""Text normalisation for item names and counts."""

import re
import unicodedata

_EDGE = ".,:;-*# "


def normalize(s: str) -> str:
    folded = unicodedata.normalize("NFKC", s).lower()
    return " ".join(folded.split()).strip(_EDGE)


def tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[\W_]+", normalize(s)) if t]


def normalize_count(s: str | None) -> str | None:
    """The first number in a printed count: "2 x" gives "2"."""
    if s is None:
        return None
    match = re.search(r"\d+", s)
    return str(int(match.group())) if match else None
