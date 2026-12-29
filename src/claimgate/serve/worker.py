"""Takes one claim at a time from a stored photo to a decision.

Every state is saved before the next step, so a restart continues where it stopped. The ledger is
asked first each time: a claim that was paid is never decided again. Anything unexpected ends in
review.
"""

import logging
from collections.abc import Callable
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread

from claimgate import settings
from claimgate.data.cord import sha256_file
from claimgate.errors import NotStored, ServiceError
from claimgate.extract.base import RETRY, Extractor
from claimgate.policy.engine import decide
from claimgate.policy.ledger import Ledger
from claimgate.route.cascade import route
from claimgate.route.confidence import score
from claimgate.schema import Extraction, Flag, Verdict
from claimgate.serve.breaker import Breaker
from claimgate.serve.budget import Budget
from claimgate.serve.bundle import Active, Bundle
from claimgate.serve.store import ClaimRow, Routed, Store
from claimgate.serve.trace import Tracer

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
# Reads a photo by the name the server knows it under. None means the photo is unknown.
Strong = Callable[[str | None, Path], Extraction]


def with_timeout(make: Callable[[], Extraction], seconds: float) -> Extraction:
    """A late answer is thrown away."""
    answers: Queue[Extraction | Exception] = Queue()

    def run() -> None:
        try:
            answers.put(make())
        except Exception as error:  # noqa: BLE001 - raised again in the caller
            answers.put(error)

    Thread(target=run, daemon=True).start()
    try:
        found = answers.get(timeout=seconds)
    except Empty:
        raise TimeoutError("the strong model took too long") from None
    if isinstance(found, Exception):
        raise found
    return found


def _review(rule_id: str, reason: str) -> Verdict:
    flag = Flag(rule_id=rule_id, level="hard", reason=reason)
    return Verdict(outcome="review", flags=[flag], authorization=None)


class Worker:
    def __init__(
        self, store: Store, ledger: Ledger, *,
        active: Callable[[], Active], bundle: Callable[[str], Bundle],
        extractor: Callable[[Bundle], Extractor], strong: Strong,
        breaker: Breaker, budget: Budget, tracer: Tracer,
        strong_cost: Callable[[Extraction], float], strong_worst_usd: float,
        strong_timeout_s: float = 60.0,
    ) -> None:
        self.store, self.ledger = store, ledger
        self.active, self.bundle, self.extractor, self.strong = active, bundle, extractor, strong
        self.breaker, self.budget, self.tracer = breaker, budget, tracer
        self.strong_cost, self.strong_worst_usd = strong_cost, strong_worst_usd
        self.strong_timeout_s = strong_timeout_s
        self.wake = Event()

    # Running

    def recover(self) -> None:
        """Claims whose payment was made just before a crash, and never noted here."""
        for row in self.store.in_state("review"):
            self.settle_if_paid(row)

    def run_once(self) -> bool:
        """Work on the oldest unfinished claim. False if there is none."""
        row = self.store.next_unfinished()
        if row is None:
            return False
        try:
            self._process(row)
        except Exception as error:  # noqa: BLE001 - tried again, then sent to a person
            log.warning("claim %s failed: %s", row.claim_id, type(error).__name__)
        return True

    def run_forever(self, stop: Event) -> None:
        while not stop.is_set():
            try:
                busy = self.run_once()
            except Exception as error:  # noqa: BLE001 - the store itself failed
                log.error("the worker could not continue: %s", type(error).__name__)
                busy = False
            if not busy:
                self.wake.wait(timeout=1.0)
                self.wake.clear()

    # One claim

    def settle_if_paid(self, row: ClaimRow) -> bool:
        """The ledger is right about payments, whatever the claim's state says."""
        paid = self.ledger.payment(row.claim_id)
        if paid is None:
            return False
        self.store.move(row.claim_id, row.state, "paid", amount_paid=paid.amount,
                        decided_by=self.ledger.source(row.claim_id))
        return True

    def _process(self, row: ClaimRow) -> None:
        if self.settle_if_paid(row):
            return
        if row.attempts >= MAX_ATTEMPTS:
            verdict = _review("ATTEMPTS", "the service failed on this claim several times")
            self.store.move(row.claim_id, row.state, "review", flags=verdict.flags,
                            decided_by="service")
            return
        self.store.add_attempt(row.claim_id)

        if row.state == "received":
            chosen = self.active().choose(row.claim_id)
            self.store.move(row.claim_id, "received", "extracting", bundle_id=chosen)
            row = self._again(row)
        if row.bundle_id is None or row.bundle_id not in self.active().ids():
            # Rolled back in the meantime. It isn't trusted any more, so a person decides.
            verdict = _review("BUNDLE", "the bundle for this claim was withdrawn")
            self.store.move(row.claim_id, row.state, "review", flags=verdict.flags,
                            decided_by="service")
            return
        bundle = self.bundle(row.bundle_id)
        if row.state == "extracting":
            routed = self._read(row, bundle)
            self.store.move(row.claim_id, "extracting", "deciding", routed=routed)
            row = self._again(row)
        self._decide(row, bundle)
        self._shadow(row)

    def _again(self, row: ClaimRow) -> ClaimRow:
        found = self.store.get(row.claim_id)
        if found is None:
            raise ServiceError("the claim disappeared")
        return found

    def _read(self, row: ClaimRow, bundle: Bundle, known: list[Extraction] | None = None) -> Routed:
        """Small model, then the strong one if the bundle has it. `known` answers are reused."""
        path = settings.resolve(row.claim.image_path)
        if sha256_file(path) != row.claim.image_sha256:
            raise ServiceError("the photo changed after it was sent")
        have = {c.method: c for c in known or []}
        small = have.get(bundle.small_method)
        if small is None:
            with self.tracer.step("extract_small", claim_id=row.claim_id, bundle=bundle.bundle_id,
                                  attempt=row.attempts + 1) as step:
                small = self.extractor(bundle).extract(path)
                if small.method != bundle.small_method:
                    raise ServiceError("another small model answered")
                step.set(model=small.method, input_tokens=small.input_tokens,
                         output_tokens=small.output_tokens, latency_ms=small.latency_ms,
                         failure=small.failure, score=score(small, bundle.confidence))
        strong = next((c for m, c in have.items() if m.startswith("strong:")), None)

        def ask() -> Extraction:
            return strong if strong is not None else self._ask_strong(row, bundle, path)

        found = route(small, ask if bundle.strong_model else None, bundle.threshold,
                      bundle.confidence)
        return Routed(accepted=found.accepted, reason=found.reason, calls=found.calls,
                      score=score(small, bundle.confidence))

    def _ask_strong(self, row: ClaimRow, bundle: Bundle, path: Path) -> Extraction:
        # Never by the file name the claimant gave: a stored answer belongs to one exact photo.
        name = self.store.known_name(row.claim.image_sha256)
        with self.tracer.step("extract_strong", claim_id=row.claim_id,
                              bundle=bundle.bundle_id) as step:
            answer = self.breaker.call(
                lambda: self.budget.call(
                    self.strong_worst_usd,
                    lambda: with_timeout(lambda: self.strong(name, path), self.strong_timeout_s),
                    self.strong_cost,
                ),
                failed=lambda e: e.failure in RETRY,
            )
            step.set(model=answer.method, input_tokens=answer.input_tokens,
                     output_tokens=answer.output_tokens, latency_ms=answer.latency_ms,
                     failure=answer.failure)
        return answer

    def _verdict(self, row: ClaimRow, routed: Routed) -> Verdict:
        if routed.accepted is None:
            return _review("ROUTE", "the receipt could not be read reliably")
        return decide(self.store.with_history(row), routed.accepted)

    def _decide(self, row: ClaimRow, bundle: Bundle) -> None:
        if row.routed is None:
            raise ServiceError("the claim has no reading")
        with self.tracer.step("decide", claim_id=row.claim_id, bundle=bundle.bundle_id,
                              route=row.routed.reason, score=row.routed.score) as step:
            verdict = self._verdict(row, row.routed)
            step.set(outcome=verdict.outcome, rules=",".join(f.rule_id for f in verdict.flags))
        amount = 0
        if verdict.outcome == "paid":
            if verdict.authorization is None:
                raise ServiceError("a payment without an authorisation")
            with self.tracer.step("pay", claim_id=row.claim_id, bundle=bundle.bundle_id):
                self.ledger.record(verdict.authorization)
                amount = self.ledger.pay(verdict.authorization).amount
        self.store.move(row.claim_id, "deciding", verdict.outcome, flags=verdict.flags,
                        amount_paid=amount, decided_by="engine")

    def _shadow(self, row: ClaimRow) -> None:
        """What the candidate would have decided. The claim is finished, and nothing is paid."""
        try:
            active = self.active()
            if active.mode != "shadow" or active.candidate is None or row.routed is None:
                return
            bundle = self.bundle(active.candidate)
            verdict = self._verdict(row, self._read(row, bundle, row.routed.calls))
            amount = verdict.authorization.amount if verdict.authorization else 0
            self.store.add_shadow(row.claim_id, bundle.bundle_id, verdict.outcome, amount)
            with self.tracer.step("shadow", claim_id=row.claim_id, bundle=bundle.bundle_id,
                                  outcome=verdict.outcome):
                pass
        except Exception as error:  # noqa: BLE001 - a candidate must not disturb the service
            log.warning("shadow run of %s failed: %s", row.claim_id, type(error).__name__)


def lookup(stored: Extractor) -> Strong:
    """Colab can't serve requests, so the service only knows answers stored by a batch."""
    def ask(name: str | None, _path: Path) -> Extraction:
        found = stored.extract(Path(name)) if name else None
        if found is None or found.failure in RETRY:
            raise NotStored("this photo has no stored answer")
        return found

    return ask
