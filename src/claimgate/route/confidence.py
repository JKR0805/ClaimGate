"""How sure the small model was of each value, from the probabilities of its tokens."""

import re
from collections.abc import Sequence
from json.decoder import scanstring  # type: ignore[attr-defined]
from typing import Literal, NamedTuple

from claimgate.schema import Extraction

Kind = Literal["min", "first"]
FIRST = "#first"  # field_probs holds "total" (lowest token) and "total#first" (first token)

_SPACE = re.compile(r"\s*")
_BARE = re.compile(r"[^\s,\]}]+")


class Span(NamedTuple):
    """The characters of a value. `end` includes the closing quote of a string, because the
    model's doubt about whether a name goes on shows there."""

    start: int
    end: int


class _Scanner:
    """Finds where each value stands. Follows the rules of `parse_receipt`."""

    def __init__(self, raw: str) -> None:
        self.raw, self.spans = raw, dict[str, Span]()

    def skip(self, at: int) -> int:
        match = _SPACE.match(self.raw, at)
        return match.end() if match else at

    def value(self, at: int, path: str) -> int:
        """Record the value that starts at `at` and return where it ends."""
        # A repeated key replaces the earlier value and everything inside it.
        for old in [p for p in self.spans if p == path or p.startswith((path + ".", path + "["))]:
            del self.spans[old]
        char = self.raw[at]
        if char == '"':
            _, end = scanstring(self.raw, at + 1, True)
            if end - at > 2:
                self.spans[path] = Span(at + 1, end)
            return int(end)
        if char == "{":
            return self.members(at, "}", path)
        if char == "[":
            return self.members(at, "]", path)
        match = _BARE.match(self.raw, at)
        if match is None:
            raise ValueError(f"no value at {at}")
        if match.group() != "null":
            self.spans[path] = Span(at, match.end())
        return match.end()

    def members(self, at: int, close: str, path: str) -> int:
        at, index = self.skip(at + 1), 0
        while self.raw[at] != close:
            if close == "}":
                key, at = scanstring(self.raw, at + 1, True)
                at = self.skip(self.skip(at) + 1)  # past the colon
                name = f"{path}.{key}" if path else key
                if name == "items" and self.raw[at] == "{":
                    name = "items[0]"  # one item without a list
                at = self.value(at, name)
            else:
                at = self.value(at, f"{path}[{index}]")
                index += 1
            at = self.skip(at)
            if self.raw[at] == ",":
                at = self.skip(at + 1)
        return at + 1


def value_spans(raw: str) -> dict[str, Span]:
    """Paths such as `total` and `items[0].price`. Empty if the text has no valid JSON object."""
    start = raw.find("{")
    if start < 0:
        return {}
    scanner = _Scanner(raw)
    try:
        scanner.value(start, "")
    except (ValueError, IndexError, RecursionError):
        return {}
    return scanner.spans


def field_probs(tokens: Sequence[tuple[str, float]], raw: str) -> dict[str, float]:
    """The lowest and the first token probability of every value.

    A token without text (a character can take several tokens) counts where it stands. If the
    tokens don't add up to the text, nothing is returned and the score becomes 0.
    """
    if "".join(text for text, _ in tokens) != raw:
        return {}
    placed, at = [], 0
    for text, prob in tokens:
        placed.append((at, at + len(text), prob))
        at += len(text)
    found = {}
    for path, span in value_spans(raw).items():
        inside = [
            p for a, b, p in placed
            if (a < span.end and b > span.start) or (a == b and span.start <= a < span.end)
        ]
        if inside:
            found[path], found[path + FIRST] = min(inside), inside[0]
    return found


def score(extraction: Extraction, kind: Kind = "min") -> float:
    """One number for the receipt: the least certain of its total, item names and item prices."""
    receipt = extraction.receipt
    if receipt is None or receipt.total is None:
        return 0.0
    paths = ["total"]
    for i, item in enumerate(receipt.items):
        paths += [f"items[{i}].name"] if item.name else []
        paths += [f"items[{i}].price"] if item.price is not None else []
    end = FIRST if kind == "first" else ""
    return min(extraction.field_probs.get(path + end, 0.0) for path in paths)
