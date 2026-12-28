import pytest

from claimgate.errors import TooLongError
from claimgate.train.collate import IGNORE, collate, join


def test_only_answer_tokens_are_trained() -> None:
    batch = collate([join([1, 2, 3], [7, 8], 10), join([1], [9], 10)], pad_id=0)
    assert batch["input_ids"] == [[1, 2, 3, 7, 8], [1, 9, 0, 0, 0]]
    assert batch["labels"] == [[IGNORE] * 3 + [7, 8], [IGNORE, 9] + [IGNORE] * 3]
    assert batch["attention_mask"] == [[1] * 5, [1, 1, 0, 0, 0]]


def test_long_input_fails() -> None:
    assert join([1, 2], [3], 3)
    with pytest.raises(TooLongError):
        join([1, 2], [3, 4], 3)
