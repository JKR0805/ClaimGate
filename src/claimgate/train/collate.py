"""Labels and padding. Plain lists, so the masking can be tested without torch."""

from collections.abc import Sequence
from typing import NamedTuple

from claimgate.errors import TooLongError

IGNORE = -100


class Encoded(NamedTuple):
    input_ids: list[int]
    labels: list[int]


def join(prompt_ids: Sequence[int], answer_ids: Sequence[int], max_length: int) -> Encoded:
    """Only the answer is trained. A conversation is never cut short."""
    if not answer_ids:
        raise ValueError("the answer has no tokens")
    length = len(prompt_ids) + len(answer_ids)
    if length > max_length:
        raise TooLongError(f"conversation has {length} tokens; max_length is {max_length}")
    return Encoded([*prompt_ids, *answer_ids], [IGNORE] * len(prompt_ids) + list(answer_ids))


def pad(rows: Sequence[Sequence[int]], value: int) -> list[list[int]]:
    """Right padding to the longest row."""
    width = max(len(r) for r in rows)
    return [[*r, *[value] * (width - len(r))] for r in rows]


def collate(batch: Sequence[Encoded], pad_id: int) -> dict[str, list[list[int]]]:
    return {
        "input_ids": pad([b.input_ids for b in batch], pad_id),
        "labels": pad([b.labels for b in batch], IGNORE),
        "attention_mask": pad([[1] * len(b.input_ids) for b in batch], 0),
    }
