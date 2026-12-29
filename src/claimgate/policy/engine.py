"""The policy engine. Pure: no model, no randomness, no clock, no storage.

Only the two functions here create an `Authorization`.
"""

import hashlib
from collections.abc import Sequence
from typing import Literal

from claimgate.agent.evidence import check, is_about
from claimgate.errors import AuthorizationError
from claimgate.normalize.money import normalize_money
from claimgate.policy.rules import PolicyConfig, Rule, build_rules, load_policy
from claimgate.schema import Authorization, Claim, Clearance, Extraction, Flag, Verdict


def authorization_id(auth: Authorization) -> str:
    """The ID that belongs to these contents. The ledger uses it to notice changed ones."""
    parts = (auth.source, auth.claim_id, auth.amount, auth.payee_account, auth.policy_version,
             auth.reviewer_id or "")
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:32]


def _authorize(
    source: Literal["engine", "human"],
    claim: Claim, amount: int, reviewer_id: str | None, version: str,
) -> Authorization:
    """Always pays the employee's own account, never the one on the claim form."""
    blank = Authorization(
        source=source, reviewer_id=reviewer_id, claim_id=claim.claim_id, amount=amount,
        payee_account=claim.employee_account, policy_version=version, authorization_id="",
    )
    return blank.model_copy(update={"authorization_id": authorization_id(blank)})


def _is_cleared(
    flag: Flag, claim: Claim, extraction: Extraction, cleared: Sequence[Clearance],
    policy: PolicyConfig,
) -> bool:
    """Only a soft flag, by a clearance that names it and whose evidence holds."""
    try:
        return flag.level == "soft" and any(
            is_about(c, flag) and check(claim, extraction, c, policy) for c in cleared
        )
    except Exception:  # noqa: BLE001 - a broken check must stop the payment
        return False


def _run(rule: Rule, claim: Claim, extraction: Extraction) -> list[Flag]:
    try:
        return rule.check(claim, extraction)
    except Exception as error:  # noqa: BLE001 - a broken rule must stop the payment
        return [Flag(rule_id=rule.rule_id, level="hard",
                     reason=f"the rule failed: {type(error).__name__}")]


def decide(
    claim: Claim,
    extraction: Extraction,
    cleared: Sequence[Clearance] = (),
    rules: Sequence[Rule] | None = None,
    config: PolicyConfig | None = None,
) -> Verdict:
    """Run every rule, then pay, reject or send to review."""
    policy = config or load_policy()
    active = build_rules(policy) if rules is None else rules
    flags = [flag for rule in active for flag in _run(rule, claim, extraction)]
    if any(f.level == "reject" for f in flags):
        return Verdict(outcome="rejected", flags=flags, authorization=None)
    if any(not _is_cleared(f, claim, extraction, cleared, policy) for f in flags):
        return Verdict(outcome="review", flags=flags, authorization=None)
    total = normalize_money(extraction.receipt.total) if extraction.receipt else None
    amount = 0 if total is None else min(claim.claimed_amount, total, claim.policy.cap)
    if amount <= 0:
        flags.append(Flag(rule_id="AMOUNT", level="hard", reason="nothing can be paid"))
        return Verdict(outcome="review", flags=flags, authorization=None)
    return Verdict(outcome="paid", flags=flags,
                   authorization=_authorize("engine", claim, amount, None, policy.version))


def authorize_review(claim: Claim, amount: int, reviewer_id: str) -> Authorization:
    """A reviewer's approval. It may be lower than the claim, never higher."""
    limit = min(claim.claimed_amount, claim.policy.cap)
    if not reviewer_id.strip():
        raise AuthorizationError("a reviewer ID is needed")
    if not 0 < amount <= limit:
        raise AuthorizationError(f"the amount must be from 1 to {limit}")
    return _authorize("human", claim, amount, reviewer_id, load_policy().version)
