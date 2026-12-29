import base64
import json
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from claimgate.errors import ServiceError
from claimgate.serve import app as service_app
from claimgate.serve.app import Keys, Service, create_app, keys_from_env
from fakes import draw_receipt
from service_kit import BAD_SUM, Kit

KEYS = Keys("claimant-key-for-tests", "reviewer-key-for-tests")
CLAIMANT, REVIEWER = {"X-API-Key": KEYS.claimant}, {"X-API-Key": KEYS.reviewer}
BASIC = {"Authorization": "Basic " + base64.b64encode(f"me:{KEYS.reviewer}".encode()).decode()}
CLAIM = {"employee_id": "EMP-0001", "payee_account": "ACC-TEST-0001", "claimed_amount": 40_000,
         "items": [{"name": "Nasi Goreng", "price": 30_000}, {"name": "Es Teh", "price": 10_000}]}


class Site:
    """The app without its background thread. `finish` does the worker's part."""

    def __init__(self, kit: Kit) -> None:
        self.kit = kit
        self.web = TestClient(create_app(
            Service(kit.store, kit.ledger, kit.worker, kit.folder / "images", KEYS, kit.close)))

    def send(self, key: str = "k1", photo: bytes | None = None, headers: Any = None,
             name: str = "r.png", **changes: Any) -> Any:
        body = photo if photo is not None else draw_receipt(self.kit.folder / "up.png").read_bytes()
        return self.web.post(
            "/claims", headers={"Idempotency-Key": key} | (CLAIMANT if headers is None else headers),
            data={"claim": json.dumps(CLAIM | changes)}, files={"image": (name, body)})

    def review(self, claim_id: str, headers: Any = None, **body: Any) -> Any:
        return self.web.post(f"/claims/{claim_id}/review", json=body,
                             headers=REVIEWER if headers is None else headers)

    def waiting(self) -> str:
        """A claim that needs a person."""
        claim_id = str(self.send(payee_account="ACC-OTHER").json()["claim_id"])
        self.kit.finish()
        return claim_id


@pytest.fixture
def site(tmp_path: Path) -> Iterator[Site]:
    yield Site(Kit(tmp_path))


def test_a_claim_from_photo_to_payment(site: Site) -> None:
    sent = site.send()
    assert sent.status_code == 202
    claim_id = sent.json()["claim_id"]
    shown = site.web.get(f"/claims/{claim_id}", headers=CLAIMANT).json()
    assert shown["state"] == "received" and shown["outcome"] is None
    site.kit.finish()
    shown = site.web.get(f"/claims/{claim_id}", headers=CLAIMANT).json()
    assert (shown["outcome"], shown["amount_paid"], shown["bundle"]) == ("paid", 40_000, "stable")
    assert site.kit.ledger.payments()[0].payee_account == "ACC-TEST-0001"


def test_the_background_worker_runs_with_the_app(tmp_path: Path) -> None:
    site = Site(Kit(tmp_path))
    with site.web:
        claim_id = site.send().json()["claim_id"]
        for _ in range(200):
            state = site.web.get(f"/claims/{claim_id}", headers=CLAIMANT).json()["state"]
            if state == "paid":
                break
            __import__("time").sleep(0.02)
    assert state == "paid"


def test_every_route_needs_a_key(site: Site) -> None:
    claim_id = site.waiting()
    for headers in ({}, {"X-API-Key": "wrong"}, {"X-API-Key": ""}, {"Authorization": "Basic %%"}):
        assert site.send("k9", headers=headers).status_code == 401
        assert site.review(claim_id, headers=headers, action="reject").status_code == 401
        for path in (f"/claims/{claim_id}", "/health", "/review"):
            assert site.web.get(path, headers=headers).status_code == 401
    assert site.review(claim_id, headers=CLAIMANT, action="reject").status_code == 403
    assert site.web.get("/review", headers=CLAIMANT).status_code == 403
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert site.web.get(path).status_code == 404
    assert site.kit.state(claim_id)[0] == "review"


def test_the_same_key_returns_the_same_claim(site: Site) -> None:
    first, second = site.send("same"), site.send("same", claimed_amount=1)
    assert first.json() == second.json() and second.status_code == 202
    assert site.send("other").json() != first.json()
    site.kit.finish()
    assert len(site.kit.ledger.payments()) == 1  # the other one is the same photo
    assert site.web.post("/claims", headers=CLAIMANT).status_code == 422


def picture(kind: str, size: tuple[int, int] = (50, 50)) -> bytes:
    out = BytesIO()
    Image.new("RGB", size).save(out, kind)
    return out.getvalue()


def test_wrong_files(site: Site) -> None:
    assert site.send(photo=picture("GIF")).status_code == 415
    assert site.send(photo=b"%PDF-1.7", name="a.png").status_code == 415
    assert site.send(photo=b"").status_code == 415
    assert site.send(photo=picture("PNG", (600, 600))[:200]).status_code == 422
    assert site.send(photo=picture("PNG", (8000, 8000))).status_code == 422
    assert site.send(photo=picture("JPEG")).status_code == 202
    assert not list((site.kit.folder / "images").glob("*.tmp"))


def test_too_large(site: Site) -> None:
    limit = service_app.MAX_IMAGE_BYTES
    assert site.send(photo=b"x" * (limit + 1)).status_code == 413
    assert site.send(photo=b"x" * (limit + 1024 * 1024)).status_code == 413
    padded = picture("PNG") + b"\0" * (limit - len(picture("PNG")))
    assert site.send(photo=padded).status_code == 202

    def chunks() -> Iterator[bytes]:
        yield b"x"

    unsized = site.web.post("/claims", headers=CLAIMANT | {"Idempotency-Key": "c"}, content=chunks())
    assert unsized.status_code == 411


def test_wrong_claims_are_refused_without_repeating_the_input(site: Site) -> None:
    for changes in ({"claimed_amount": -1}, {"claimed_amount": "SECRET"}, {"employee_id": "EMP-X"},
                    {"policy": {"cap": 10**9}}, {"employee_account": "SECRET"}, {"items": []}):
        answer = site.send(**changes)
        assert answer.status_code == 422 and "SECRET" not in answer.text
    assert site.kit.store.next_unfinished() is None


def test_a_reviewer_pays_a_lower_amount_once_to_the_employee(site: Site) -> None:
    claim_id = site.waiting()
    for amount in (0, -5, 40_001, 10**9, "30000", 1.5, None):
        assert site.review(claim_id, action="approve", amount=amount).status_code == 422
    assert site.review(claim_id, action="reject", amount=5).status_code == 422
    done = site.review(claim_id, action="approve", amount=30_000)
    assert done.status_code == 200 and done.json()["decided_by"] == "human"
    assert site.kit.state(claim_id) == ("paid", 30_000)
    (paid,) = site.kit.ledger.payments()
    assert (paid.amount, paid.payee_account) == (30_000, "ACC-TEST-0001")
    assert site.review(claim_id, action="approve", amount=30_000).status_code == 409
    assert site.review(claim_id, action="reject").status_code == 409
    assert site.kit.store.human_decisions() == [(claim_id, KEYS.reviewer_id, "approve", 30_000)]
    assert KEYS.reviewer not in KEYS.reviewer_id


def test_rejecting_and_unknown_claims(site: Site) -> None:
    claim_id = site.waiting()
    assert site.review(claim_id, action="reject").json()["state"] == "rejected"
    assert site.review(claim_id, action="approve", amount=5).status_code == 409
    assert site.review("CLM-none", action="reject").status_code == 404
    assert site.web.get("/claims/CLM-none", headers=CLAIMANT).status_code == 404
    unfinished = site.send("later", photo=picture("PNG")).json()["claim_id"]
    assert site.review(unfinished, action="approve", amount=5).status_code == 409
    assert site.kit.ledger.payments() == []


def test_what_a_person_rejected_is_not_paid_when_sent_again(site: Site) -> None:
    claim_id = site.waiting()
    photo = (site.kit.folder / "up.png").read_bytes()
    assert site.review(claim_id, action="reject").status_code == 200
    same = site.send("again", photo, claimed_amount=10_000,
                     items=[{"name": "Es Teh", "price": 10_000}]).json()["claim_id"]
    with Image.open(BytesIO(photo)) as opened:
        out = BytesIO()
        opened.save(out, "JPEG", quality=70)
    new_photo = site.send("new photo", out.getvalue()).json()["claim_id"]
    site.kit.finish()
    assert site.kit.state(same) == ("rejected", 0) and site.kit.state(new_photo) == ("review", 0)
    assert site.kit.ledger.payments() == []


def test_the_reviewer_sees_later_claims_with_the_same_photo(site: Site) -> None:
    first = site.waiting()
    second = site.send("k2", payee_account="ACC-OTHER", employee_id="EMP-0002").json()["claim_id"]
    site.kit.finish()
    assert site.review(second, action="approve", amount=9_000).status_code == 200
    page = site.web.get("/review", headers=REVIEWER).text
    data = json.loads(page.split('type="application/json"')[1].split(">", 1)[1].split("</script>")[0])
    (shown,) = data["claims"]
    assert shown["claim_id"] == first
    assert shown["same_photo"] == [{"claim_id": second, "employee_id": "EMP-0002",
                                    "state": "paid", "amount_paid": 9_000}]


def test_a_payment_made_before_a_crash_stops_a_second_review(site: Site) -> None:
    claim_id = site.waiting()
    row = site.kit.store.get(claim_id)
    assert row
    approval = service_app.authorize_review(row.claim, 20_000, "rev")
    site.kit.ledger.record(approval)
    site.kit.ledger.pay(approval)
    assert site.review(claim_id, action="reject").status_code == 409
    assert site.kit.state(claim_id) == ("paid", 20_000)


def test_the_browser_sign_in_works_only_from_the_page_itself(site: Site) -> None:
    asked = site.web.get("/review")
    assert asked.status_code == 401 and asked.headers["www-authenticate"].startswith("Basic")
    assert site.web.get("/review", headers=BASIC).status_code == 200
    claim_id = site.waiting()
    for origin in ({}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}):
        assert site.review(claim_id, headers=BASIC | origin, action="reject").status_code == 401
    own = BASIC | {"Sec-Fetch-Site": "same-origin"}
    assert site.review(claim_id, headers=own, action="reject").status_code == 200


def test_the_review_page_treats_claims_as_text(tmp_path: Path) -> None:
    site = Site(Kit(tmp_path, reads=BAD_SUM))
    evil = "</script><script>alert(1)</script><img src=x onerror=alert(2)>"
    site.send(note=evil, items=[{"name": evil[:150], "price": 5}])
    site.kit.finish()
    page = site.web.get("/review", headers=REVIEWER)
    assert "alert(1)" in page.text and "<script>alert" not in page.text
    assert "<img src=x" not in page.text and "__" not in page.text.split("<script")[0]
    assert "innerHTML" not in page.text
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert page.headers["cache-control"] == "no-store"


def test_health(site: Site) -> None:
    shown = site.web.get("/health", headers=CLAIMANT).json()
    assert shown["bundles"]["stable"] == "stable" and shown["breaker"] == "closed"
    assert shown["budget_left_usd"] == 1.0


def test_keys_must_be_set_long_and_different(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("claimgate.settings.load_env", lambda: None)
    for claimant, reviewer in (("", ""), ("a" * 16, ""), ("a" * 16, "b" * 15), ("a" * 16, "a" * 16)):
        monkeypatch.setenv(service_app.API_KEY, claimant)
        monkeypatch.setenv(service_app.REVIEWER_KEY, reviewer)
        with pytest.raises(ServiceError):
            keys_from_env()
    monkeypatch.setenv(service_app.REVIEWER_KEY, "b" * 16)
    assert keys_from_env().role("b" * 16) == "reviewer"
