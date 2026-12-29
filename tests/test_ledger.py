import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from claimgate.errors import LedgerError
from claimgate.policy.engine import authorize_review, decide
from claimgate.policy.ledger import Ledger, Payment
from claimgate.schema import Authorization
from fakes import make_claim, make_extraction


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    book = Ledger(tmp_path / "ledger.sqlite")
    yield book
    book.close()


def engine_auth(claim_id: str = "CLM-1") -> Authorization:
    auth = decide(make_claim(claim_id=claim_id), make_extraction()).authorization
    assert auth is not None
    return auth


def test_pays_what_was_recorded(ledger: Ledger) -> None:
    auth = engine_auth()
    ledger.record(auth)
    assert ledger.payments() == []  # recording pays nothing
    paid = ledger.pay(auth)
    assert paid == Payment("CLM-1", auth.authorization_id, 40_000, "ACC-TEST-0001")
    assert ledger.payment("CLM-1") == paid and ledger.payments() == [paid]


def test_a_repeat_returns_the_first_payment(ledger: Ledger) -> None:
    auth = engine_auth()
    for _ in range(3):
        ledger.record(auth)
        ledger.pay(auth)
    assert len(ledger.payments()) == 1


def test_unrecorded_is_refused(ledger: Ledger, tmp_path: Path) -> None:
    auth = engine_auth()
    other = Ledger(tmp_path / "other.sqlite")
    other.record(auth)  # another database does not count
    other.close()
    with pytest.raises(LedgerError, match="not recorded"):
        ledger.pay(auth)
    assert ledger.payments() == []


@pytest.mark.parametrize("change", [
    {"amount": 900_000}, {"payee_account": "ACC-TEST-9999"}, {"claim_id": "CLM-2"},
    {"source": "human", "reviewer_id": "REV-1"}, {"policy_version": "v0"},
])
def test_forged_is_refused(ledger: Ledger, change: dict[str, object]) -> None:
    auth = engine_auth()
    forged = auth.model_copy(update=change)
    with pytest.raises(LedgerError, match="does not belong"):
        ledger.record(forged)
    ledger.record(auth)
    with pytest.raises(LedgerError, match="differs"):
        ledger.pay(forged)
    assert ledger.payments() == []


def test_a_claim_is_paid_once_whoever_approves(ledger: Ledger) -> None:
    first, second = engine_auth(), authorize_review(make_claim(), 10_000, "REV-1")
    ledger.record(first)
    ledger.record(second)
    ledger.pay(second)
    with pytest.raises(LedgerError, match="already paid"):
        ledger.pay(first)
    assert [p.amount for p in ledger.payments()] == [10_000]


def test_the_database_itself_refuses(ledger: Ledger, tmp_path: Path) -> None:
    first, second = engine_auth(), authorize_review(make_claim(), 10_000, "REV-1")
    for auth in (first, second):
        ledger.record(auth)
    paid = ledger.pay(first)
    raw = sqlite3.connect(tmp_path / "ledger.sqlite")
    raw.execute("PRAGMA foreign_keys = ON")
    for statement in (
        f"INSERT INTO payments VALUES ('CLM-1', '{second.authorization_id}', 1, 'A')",
        f"INSERT INTO payments VALUES ('CLM-2', '{first.authorization_id}', 1, 'A')",
        "INSERT INTO payments VALUES ('CLM-2', 'unknown', 1, 'A')",
        "UPDATE payments SET amount = 1", "DELETE FROM payments",
        "UPDATE authorizations SET amount = 1", "DELETE FROM authorizations",
    ):
        with pytest.raises(sqlite3.IntegrityError):
            raw.execute(statement)
    raw.close()
    assert ledger.payments() == [paid]


def test_payments_survive_a_restart(tmp_path: Path) -> None:
    path, auth = tmp_path / "ledger.sqlite", engine_auth()
    before = Ledger(path)
    before.record(auth)
    before.close()  # stopped between recording and paying
    after = Ledger(path)
    paid = after.pay(auth)
    after.close()
    last = Ledger(path)
    assert last.pay(auth) == paid and last.payments() == [paid]
    last.close()


def test_simultaneous_payments(tmp_path: Path) -> None:
    path = tmp_path / "ledger.sqlite"
    books = [Ledger(path) for _ in range(4)]  # separate connections, as separate processes have
    auths = [authorize_review(make_claim(), amount, "REV-1") for amount in range(1, 17)]
    for auth in auths:
        books[0].record(auth)

    def attempt(i: int) -> bool:
        try:
            books[i % 4].pay(auths[i % 16])
            return True
        except LedgerError:
            return False

    with ThreadPoolExecutor(8) as pool:
        worked = list(pool.map(attempt, range(64)))
    assert len(books[0].payments()) == 1 and sum(worked) == 4  # the winner and its 3 repeats
    for book in books:
        book.close()
