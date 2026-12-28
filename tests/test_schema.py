import pytest
from pydantic import ValidationError

from claimgate.schema import Authorization, LineItem, Receipt


def test_extra_fields_are_refused() -> None:
    with pytest.raises(ValidationError):
        LineItem.model_validate({"name": "a", "colour": "red"})


def test_receipt_defaults_are_empty() -> None:
    assert Receipt().items == []
    assert Receipt().total is None


def test_authorization_cannot_be_changed() -> None:
    auth = Authorization(
        source="engine", reviewer_id=None, claim_id="c", amount=1,
        payee_account="a", policy_version="v1", authorization_id="x",
    )
    with pytest.raises(ValidationError):
        auth.amount = 2  # type: ignore[misc]
