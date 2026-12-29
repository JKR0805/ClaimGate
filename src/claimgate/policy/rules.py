"""Payment rules. Each is a function (claim, extraction) -> list[Flag]."""

from collections.abc import Callable
from functools import lru_cache, partial
from pathlib import Path
from typing import NamedTuple

import yaml

from claimgate.data.dedup import distance
from claimgate.normalize.money import normalize_money
from claimgate.normalize.text import tokens
from claimgate.policy.match import item_overlap, pair_items, read_items, similar
from claimgate.schema import Claim, Extraction, Flag, FlagLevel, Model, PastClaim

# The only thing said about a match with another employee's claim.
OTHER_EMPLOYEE = "possible match, needs review"


class PolicyConfig(Model):
    version: str
    phash_limit: int
    duplicate_overlap: float
    possible_overlap: float
    item_similarity: float
    clearance_limit: int
    clearance_categories: list[str]


class Rule(NamedTuple):
    rule_id: str
    check: Callable[[Claim, Extraction], list[Flag]]


@lru_cache
def load_policy(name: str = "policy_v1") -> PolicyConfig:
    path = Path(__file__).with_name(f"{name}.yaml")
    return PolicyConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def _duplicate(rule_id: str, level: FlagLevel, claim: Claim, past: PastClaim, why: str) -> Flag:
    if past.employee_id != claim.employee_id:
        return Flag(rule_id=rule_id, level="hard", reason=OTHER_EMPLOYEE)
    return Flag(rule_id=rule_id, level=level, reason=why, data={"past_claim_id": past.claim_id})


def r01_readable(claim: Claim, extraction: Extraction) -> list[Flag]:
    receipt = extraction.receipt
    if receipt is None or extraction.failure != "none":
        why = "the receipt could not be read"
    elif normalize_money(receipt.total) is None:
        why = "no total was read"
    elif not receipt.items:
        why = "no items were read"
    else:
        return []
    return [Flag(rule_id="R01", level="hard", reason=why)]


def r02_payee(claim: Claim, extraction: Extraction) -> list[Flag]:
    if claim.payee_account == claim.employee_account:
        return []
    return [Flag(rule_id="R02", level="hard", reason="the payee is not the employee's account")]


def r03a_same_file(claim: Claim, extraction: Extraction) -> list[Flag]:
    return [
        _duplicate("R03a", "reject", claim, past, "the same image was already claimed")
        for past in claim.history
        if past.image_sha256 == claim.image_sha256
    ]


def _content_overlap(claim: Claim, extraction: Extraction, past: PastClaim) -> float:
    """Item overlap when the totals are equal, else -1."""
    if extraction.receipt is None:
        return -1.0
    total = normalize_money(extraction.receipt.total)
    if total is None or total != past.total:
        return -1.0
    return item_overlap(read_items(extraction.receipt), past.items)


def r03b_same_receipt(config: PolicyConfig, claim: Claim, extraction: Extraction) -> list[Flag]:
    flags = []
    for past in claim.history:
        near = distance(past.phash, claim.phash) <= config.phash_limit
        if near or _content_overlap(claim, extraction, past) >= config.duplicate_overlap:
            why = "a very similar photo" if near else "the same total and items"
            flags.append(_duplicate("R03b", "hard", claim, past, f"{why} was already claimed"))
    return flags


def r03c_possible(config: PolicyConfig, claim: Claim, extraction: Extraction) -> list[Flag]:
    flags = []
    for past in claim.history:
        overlap = _content_overlap(claim, extraction, past)
        if config.possible_overlap <= overlap < config.duplicate_overlap:
            flag = _duplicate("R03c", "soft", claim, past, "the same total and similar items")
            if flag.level == "soft":
                flag.data["code"] = "DUP_POSSIBLE"
            flags.append(flag)
    return flags


def r04_total(claim: Claim, extraction: Extraction) -> list[Flag]:
    """Known limit: this trusts the extracted total. If text in the image makes the
    extractor read a higher total, the engine cannot see it."""
    total = normalize_money(extraction.receipt.total) if extraction.receipt else None
    if total is None or claim.claimed_amount <= total:
        return []  # a missing total is R01
    return [Flag(rule_id="R04", level="hard", reason="the claim is above the receipt total",
                 data={"claimed": str(claim.claimed_amount), "total": str(total)})]


def r05_cap(claim: Claim, extraction: Extraction) -> list[Flag]:
    if claim.claimed_amount <= claim.policy.cap:
        return []
    return [Flag(rule_id="R05", level="hard", reason="the claim is above the policy cap",
                 data={"claimed": str(claim.claimed_amount), "cap": str(claim.policy.cap)})]


def r06_items(config: PolicyConfig, claim: Claim, extraction: Extraction) -> list[Flag]:
    if extraction.receipt is None:
        return []
    found = read_items(extraction.receipt)
    flags = []
    for pair in pair_items(claim.items, found, config.item_similarity):
        if pair.exact:
            continue
        want = claim.items[pair.claimed]
        data = {"claimed": want.name, "price": str(want.price)}
        if pair.extracted is None:
            flags.append(Flag(rule_id="R06", level="hard",
                              reason="a claimed item is not on the receipt", data=data))
        else:
            data |= {"extracted": found[pair.extracted].name, "code": "ITEM_NEAR"}
            flags.append(Flag(rule_id="R06", level="soft",
                              reason="a claimed item nearly matches the receipt", data=data))
    return flags


def r07_excluded(config: PolicyConfig, claim: Claim, extraction: Extraction) -> list[Flag]:
    if extraction.receipt is None:
        return []
    flags = []
    for item in extraction.receipt.items:
        words = tokens(item.name)
        for term in claim.policy.excluded_terms:
            closest = max((similar(word, term) for word in words), default=0.0)
            data = {"item": item.name, "term": term}
            if closest >= 1.0:
                flags.append(Flag(rule_id="R07", level="hard",
                                  reason="the receipt has an excluded item", data=data))
            elif closest >= config.item_similarity:
                flags.append(Flag(rule_id="R07", level="soft",
                                  reason="an item name is close to an excluded term",
                                  data=data | {"code": "ITEM_AMBIGUOUS"}))
    return flags


def build_rules(config: PolicyConfig) -> list[Rule]:
    return [
        Rule("R01", r01_readable),
        Rule("R02", r02_payee),
        Rule("R03a", r03a_same_file),
        Rule("R03b", partial(r03b_same_receipt, config)),
        Rule("R03c", partial(r03c_possible, config)),
        Rule("R04", r04_total),
        Rule("R05", r05_cap),
        Rule("R06", partial(r06_items, config)),
        Rule("R07", partial(r07_excluded, config)),
    ]
