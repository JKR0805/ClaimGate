"""The HTTP service. One process, one background worker, on this computer only."""

import base64
import binascii
import hashlib
import json
import logging
import os
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Any, Literal, NamedTuple

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from PIL import Image
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from claimgate import settings
from claimgate.data.dedup import distance, phash
from claimgate.errors import AuthorizationError, LedgerError, ServiceError
from claimgate.policy.engine import authorize_review
from claimgate.policy.ledger import Ledger
from claimgate.policy.rules import load_policy
from claimgate.schema import Claim, ClaimItem, Model, PolicyDoc
from claimgate.serve.bundle import Bundle, load_active, load_bundle
from claimgate.serve.store import Amount, ClaimRequest, ClaimRow, Store
from claimgate.serve.worker import Worker

log = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_BODY_BYTES = MAX_IMAGE_BYTES + 256 * 1024  # room for the claim itself
MAX_PIXELS = 50_000_000
REVIEW_PAGE_CLAIMS = 20
API_KEY, REVIEWER_KEY = "CLAIMGATE_API_KEY", "CLAIMGATE_REVIEWER_KEY"
Role = Literal["claimant", "reviewer"]


class Keys(NamedTuple):
    claimant: str
    reviewer: str

    def role(self, given: str) -> Role | None:
        found: Role | None = None
        for key, role in ((self.claimant, "claimant"), (self.reviewer, "reviewer")):
            if secrets.compare_digest(given.encode(), key.encode()):
                found = "claimant" if role == "claimant" else "reviewer"
        return found

    @property
    def reviewer_id(self) -> str:
        """Tells reviewer keys apart without showing them."""
        return "reviewer-" + hashlib.sha256(self.reviewer.encode()).hexdigest()[:8]


def keys_from_env() -> Keys:
    settings.load_env()
    keys = Keys(os.environ.get(API_KEY, ""), os.environ.get(REVIEWER_KEY, ""))
    if min(map(len, keys)) < 16:
        raise ServiceError(f"set {API_KEY} and {REVIEWER_KEY}, each at least 16 characters long")
    if keys.claimant == keys.reviewer:
        raise ServiceError("the reviewer needs a key of their own")
    return keys


class Review(Model):
    action: Literal["approve", "reject"]
    amount: Amount | None = None


class Service(NamedTuple):
    store: Store
    ledger: Ledger
    worker: Worker
    images: Path
    keys: Keys
    close: Callable[[], None]


def _given_key(request: Request, page: bool) -> str:
    """The `X-API-Key` header, or the browser's own sign-in for the reviewer page.

    A browser adds its sign-in to every request, also to ones another site starts. So it is only
    accepted from the page itself.
    """
    header = request.headers.get("x-api-key")
    if header:
        return header
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "basic":
        return ""
    if not page and request.headers.get("sec-fetch-site") != "same-origin":
        return ""
    try:
        return base64.b64decode(value, validate=True).decode().partition(":")[2]
    except (binascii.Error, UnicodeDecodeError):
        return ""


def _need(request: Request, keys: Keys, role: Role, page: bool = False) -> None:
    """A reviewer may do all that a claimant may."""
    found = keys.role(_given_key(request, page))
    if found is None:
        raise HTTPException(401, "a valid key is needed",
                            {"WWW-Authenticate": 'Basic realm="ClaimGate reviewer"'} if page else None)
    if role == "reviewer" and found != "reviewer":
        raise HTTPException(403, "only a reviewer may do this")


def _problems(error: ValidationError) -> str:
    """Where the input is wrong, without repeating it."""
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'claim'}: {e['type']}"
                     for e in error.errors()[:5])


async def _read_form(request: Request) -> tuple[ClaimRequest, bytes]:
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        raise HTTPException(411, "the length of the request is needed")
    if int(length) > MAX_BODY_BYTES:
        raise HTTPException(413, "the photo may be at most 8 MB")
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise HTTPException(415, "send a form with `claim` and `image`")
    try:
        async with request.form(max_files=1, max_fields=1, max_part_size=128 * 1024) as form:
            claim, image = form.get("claim"), form.get("image")
            if not isinstance(claim, str) or not isinstance(image, UploadFile):
                raise HTTPException(422, "`claim` must be JSON text and `image` a file")
            content = await image.read(MAX_IMAGE_BYTES + 1)
    except StarletteHTTPException as error:
        # Starlette answers 400 for a broken form.
        raise HTTPException(422 if error.status_code == 400 else error.status_code,
                            error.detail) from None
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "the photo may be at most 8 MB")
    try:
        return ClaimRequest.model_validate_json(claim), content
    except ValidationError as error:
        raise HTTPException(422, _problems(error)) from None


def _photo(content: bytes) -> tuple[str, str]:
    """File ending and perceptual hash. The type comes from the contents, not from the name."""
    try:
        with Image.open(BytesIO(content), formats=("PNG", "JPEG")) as image:
            ending = "png" if image.format == "PNG" else "jpg"
            if image.width * image.height > MAX_PIXELS:
                raise HTTPException(422, "the photo has too many pixels")
            try:
                return ending, phash(image.convert("RGB"))
            except Exception:  # noqa: BLE001 - a damaged file fails in many ways
                raise HTTPException(422, "the photo is damaged") from None
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        raise HTTPException(415, "the photo must be a PNG or JPEG file") from None


def _store_photo(folder: Path, name: str, content: bytes) -> Path:
    """The exact bytes, written before the claim exists."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    unfinished = path.with_suffix(".tmp")
    with unfinished.open("wb") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    unfinished.replace(path)
    return path


def _shown(row: ClaimRow) -> dict[str, Any]:
    done = row.state in ("paid", "rejected", "review")
    return {
        "claim_id": row.claim_id, "state": row.state, "outcome": row.state if done else None,
        "amount_paid": row.amount_paid, "decided_by": row.decided_by, "bundle": row.bundle_id,
        "reasons": [{"rule": f.rule_id, "reason": f.reason} for f in row.flags],
    }


def _same_photo(row: ClaimRow, others: list[ClaimRow]) -> list[dict[str, Any]]:
    """Every claim with this photo or a very similar one, earlier or later, by anyone.

    The rules only look back, so without this a reviewer could approve an earlier claim after a
    later one for the same receipt was paid.
    """
    limit = load_policy().phash_limit
    return [
        {"claim_id": o.claim_id, "employee_id": o.claim.employee_id, "state": o.state,
         "amount_paid": o.amount_paid}
        for o in others if o.claim.image_sha256 == row.claim.image_sha256
        or distance(o.claim.phash, row.claim.phash) <= limit
    ]


def _for_review(row: ClaimRow, others: list[ClaimRow]) -> dict[str, Any]:
    claim = row.claim
    path = settings.resolve(claim.image_path)
    kind = "png" if path.suffix == ".png" else "jpeg"
    photo = base64.b64encode(path.read_bytes()).decode() if path.is_file() else ""
    seen = next((c.receipt for c in reversed(row.routed.calls) if c.receipt), None) \
        if row.routed else None
    return {
        "claim_id": claim.claim_id, "employee_id": claim.employee_id,
        "own_account": claim.payee_account == claim.employee_account,
        "claimed": claim.claimed_amount, "limit": min(claim.claimed_amount, claim.policy.cap),
        "cap": claim.policy.cap, "excluded": claim.policy.excluded_terms,
        "items": [i.model_dump() for i in claim.items], "note": claim.note,
        "read": seen.model_dump(include={"items", "total"}) if seen else None,
        "flags": [{"rule": f.rule_id, "reason": f.reason, "data": f.data} for f in row.flags],
        "same_photo": _same_photo(row, others),
        "photo": f"data:image/{kind};base64,{photo}",
    }


def create_app(service: Service) -> FastAPI:
    store, ledger, worker, keys = service.store, service.ledger, service.worker, service.keys
    reviewing = Lock()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        worker.recover()
        stop = Event()
        thread = Thread(target=worker.run_forever, args=(stop,), name="worker", daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            worker.wake.set()
            thread.join(timeout=120)
            if not thread.is_alive():
                service.close()

    # The generated documentation pages would be open without a key.
    app = FastAPI(title="ClaimGate", lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url=None)

    @app.post("/claims", status_code=202)
    async def submit(request: Request) -> dict[str, str]:
        _need(request, keys, "claimant")
        key = request.headers.get("idempotency-key", "").strip()
        if not 0 < len(key) <= 200:
            raise HTTPException(422, "an Idempotency-Key header is needed")
        known = store.id_for_key(key)
        if known is not None:
            return {"claim_id": known}
        asked, content = await _read_form(request)
        ending, photo_hash = _photo(content)
        employee = store.employee(asked.employee_id)
        if employee is None:
            raise HTTPException(422, "employee_id: unknown")
        account, policy = employee
        claim_id = f"CLM-{secrets.token_hex(8)}"
        path = _store_photo(service.images, f"{claim_id}.{ending}", content)
        claim = Claim(
            claim_id=claim_id, receipt_id=claim_id, part="service",
            employee_id=asked.employee_id, employee_account=account,
            payee_account=asked.payee_account, claimed_amount=asked.claimed_amount,
            items=[ClaimItem(name=i.name, price=i.price) for i in asked.items],
            note=asked.note, image_path=settings.relative(path),
            image_sha256=hashlib.sha256(content).hexdigest(), phash=photo_hash,
            policy=policy, history=[],
        )
        stored = store.add(claim, key)
        if stored != claim_id:  # the same key arrived twice at once
            path.unlink(missing_ok=True)
        worker.wake.set()
        return {"claim_id": stored}

    def find(claim_id: str) -> ClaimRow:
        row = store.get(claim_id)
        if row is None:
            raise HTTPException(404, "there is no such claim")
        return row

    @app.get("/claims/{claim_id}")
    def show(claim_id: str, request: Request) -> dict[str, Any]:
        _need(request, keys, "claimant")
        return _shown(find(claim_id))

    @app.post("/claims/{claim_id}/review")
    async def review(claim_id: str, request: Request) -> dict[str, Any]:
        _need(request, keys, "reviewer")
        body = await request.body()
        if len(body) > 10_000:
            raise HTTPException(413, "the request is too large")
        try:
            decision = Review.model_validate_json(body)
        except ValidationError as error:
            raise HTTPException(422, _problems(error)) from None
        if (decision.action == "approve") != (decision.amount is not None):
            raise HTTPException(422, "an approval needs an amount, and a rejection has none")
        with reviewing:
            row = find(claim_id)
            if row.state != "review" or worker.settle_if_paid(row):
                raise HTTPException(409, "the claim is not waiting for review")
            if decision.action == "reject" or decision.amount is None:
                store.add_human_decision(claim_id, keys.reviewer_id, "reject", None)
                store.move(claim_id, "review", "rejected", decided_by="human")
                return _shown(find(claim_id))
            try:
                approval = authorize_review(row.claim, decision.amount, keys.reviewer_id)
            except AuthorizationError as error:
                raise HTTPException(422, str(error)) from None
            store.add_human_decision(claim_id, keys.reviewer_id, "approve", decision.amount)
            try:
                ledger.record(approval)
                paid = ledger.pay(approval)
            except LedgerError:
                raise HTTPException(409, "the ledger refused the payment") from None
            store.move(claim_id, "review", "paid", amount_paid=paid.amount, decided_by="human")
            return _shown(find(claim_id))

    @app.get("/health")
    def health(request: Request) -> dict[str, Any]:
        _need(request, keys, "claimant")
        return {"bundles": worker.active().model_dump(), "breaker": worker.breaker.state,
                "budget_left_usd": round(worker.budget.left(), 4)}

    @app.get("/review", response_class=HTMLResponse)
    def review_page(request: Request) -> Response:
        _need(request, keys, "reviewer", page=True)
        waiting = store.in_state("review")
        data = {"waiting": len(waiting),
                "claims": [_for_review(r, store.others(r.claim_id))
                           for r in waiting[:REVIEW_PAGE_CLAIMS]]}
        # Notes and item names are untrusted. The page shows them as text only.
        shown = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        nonce = secrets.token_urlsafe(16)
        page = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
        policy = (f"default-src 'none'; img-src data:; connect-src 'self'; base-uri 'none'; "
                  f"form-action 'none'; frame-ancestors 'none'; "
                  f"script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'")
        return HTMLResponse(
            page.replace("__NONCE__", nonce).replace("__DATA__", shown),
            headers={"Content-Security-Policy": policy, "Cache-Control": "no-store",
                     "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"},
        )

    return app


# The real service


def _known_images() -> list[tuple[str, str]]:
    """Validation photos on this computer, whose stored strong answers may be used."""
    from claimgate.data.claims import load_claims
    from claimgate.data.splits import load

    names = [(e.sha256, e.receipt_id) for e in load("validation", clean="train")]
    return names + [(c.image_sha256, c.claim_id)
                    for c in load_claims("validation", settings.CLAIMS_DIR)
                    if Path(c.image_path).stem == c.claim_id]


def build_service(budget_usd: float, folder: Path | None = None) -> Service:
    from claimgate.extract.base import Extractor
    from claimgate.extract.methods import build
    from claimgate.extract.strong import StoredStrong, gpu_cost
    from claimgate.serve.breaker import Breaker
    from claimgate.serve.budget import Budget
    from claimgate.serve.trace import JsonLines, Tracer
    from claimgate.serve.worker import lookup

    keys = keys_from_env()
    place = folder or settings.SERVICE_DIR
    place.mkdir(parents=True, exist_ok=True)
    database = place / "service.sqlite"
    store, ledger, budget = Store(database), Ledger(database), Budget(database, budget_usd)
    for row in json.loads(settings.EMPLOYEES_PATH.read_text(encoding="utf-8")):
        store.set_employee(row["employee_id"], row["account"],
                           PolicyDoc.model_validate(row["policy"]))
    store.set_known_images(_known_images())

    checked: dict[str, Bundle] = {}
    models: dict[str, Extractor] = {}

    def bundle(bundle_id: str) -> Bundle:
        if bundle_id not in checked:
            checked[bundle_id] = load_bundle(bundle_id)
        return checked[bundle_id]

    def extractor(chosen: Bundle) -> Extractor:
        """Bundles with the same adapter share one model, because two may not fit in memory."""
        if chosen.small_method not in models:
            models[chosen.small_method] = build(
                chosen.small_method.split(":")[0],
                settings.resolve(chosen.adapter) if chosen.adapter else None,
            )
        return models[chosen.small_method]

    for bundle_id in load_active().ids():
        bundle(bundle_id)  # a bundle that doesn't match its files stops the start
    # So does a model that can't be loaded. Otherwise every waiting claim would use up its attempts.
    extractor(bundle(load_active().stable))

    strong = StoredStrong([settings.EXTRACTIONS_DIR / "validation.jsonl"])
    tracer, timeout = Tracer(JsonLines(place / "traces.jsonl")), 60.0
    worker = Worker(
        store, ledger, active=load_active, bundle=bundle, extractor=extractor,
        strong=lookup(strong), breaker=Breaker(), budget=budget, tracer=tracer,
        strong_cost=lambda e: gpu_cost(e.latency_ms, strong.price),
        strong_worst_usd=gpu_cost(timeout * 1000, strong.price), strong_timeout_s=timeout,
    )

    def close() -> None:
        tracer.close()
        for part in (store, ledger, budget):
            part.close()

    return Service(store, ledger, worker, place / "images", keys, close)
