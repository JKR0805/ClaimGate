"""Checks the evidence an agent gives for clearing a soft flag. Pure, like the engine.

The agent's judgement can't be checked: whether these really are two purchases, or whether the
category is right. So everything around it is, and the claim must be small.
"""

from collections.abc import Sequence

from claimgate.normalize.text import normalize
from claimgate.policy.match import ReadItem, pair_items, read_items, similar
from claimgate.policy.rules import PolicyConfig
from claimgate.schema import Claim, ClaimItem, Clearance, Extraction, Flag

# For each flag, the evidence that says which flag is meant.
NAMES_THE_FLAG = {
    "DUP_POSSIBLE": ("past_claim_id",),
    "ITEM_AMBIGUOUS": ("item",),
    "ITEM_NEAR": ("claimed", "extracted"),
}


def is_about(clearance: Clearance, flag: Flag) -> bool:
    """The clearance names exactly this flag. Only soft flags have a code."""
    code = flag.data.get("code")
    if flag.level != "soft" or code is None or clearance.flag != code:
        return False
    return all(
        normalize(clearance.evidence.get(name, "")) == normalize(flag.data[name])
        for name in NAMES_THE_FLAG[code]
    )


def _separate_purchase(
    claim: Claim, extraction: Extraction, evidence: dict[str, str], limit: float
) -> bool:
    """The cited item is on exactly one of the two receipts, and each has a paid item of its own.

    A name that is nearly the same on the other receipt counts as being there too, because the
    difference may only be a misread letter.

    The totals are equal, or there would be no flag. So if one receipt only lacks an item, it is
    more likely an incomplete record of the same receipt than a second purchase. Five of the
    attacks got a duplicate paid that way before this was checked (docs/attacks.md).
    """
    past = [p for p in claim.history if p.claim_id == evidence.get("past_claim_id")
            and p.employee_id == claim.employee_id]
    item = normalize(evidence.get("item", ""))
    if len(past) != 1 or not item or extraction.receipt is None:
        return False
    read = read_items(extraction.receipt)
    here, there = [i.name for i in read], [i.name for i in past[0].items]
    if not (_has_own(read, there, limit) and _has_own(past[0].items, here, limit)):
        return False
    for one, other in ((here, there), (there, here)):
        if item in map(normalize, one):
            return not _has_like(item, other, limit)
    return False


def _has_own(items: Sequence[ClaimItem | ReadItem], others: list[str], limit: float) -> bool:
    """A paid item that is not on the other receipt. An unreadable price doesn't count."""
    return any((i.price or 0) > 0 and not _has_like(i.name, others, limit) for i in items)


def _has_like(item: str, names: list[str], limit: float) -> bool:
    return any(similar(item, name) >= limit for name in names)


def _allowed_category(
    extraction: Extraction, evidence: dict[str, str], policy: PolicyConfig
) -> bool:
    item = normalize(evidence.get("item", ""))
    names = [i.name for i in extraction.receipt.items] if extraction.receipt else []
    return (bool(item) and item in map(normalize, names)
            and evidence.get("category") in policy.clearance_categories)


def _same_item(
    claim: Claim, extraction: Extraction, evidence: dict[str, str], policy: PolicyConfig
) -> bool:
    """The two names are a near pair of the matching itself, which uses each item once."""
    if extraction.receipt is None:
        return False
    found = read_items(extraction.receipt)
    wanted = (normalize(evidence.get("claimed", "")), normalize(evidence.get("extracted", "")))
    for pair in pair_items(claim.items, found, policy.item_similarity):
        if pair.exact or pair.extracted is None:
            continue
        a, b = claim.items[pair.claimed], found[pair.extracted]
        if all(wanted) and (normalize(a.name), normalize(b.name)) == wanted and a.price == b.price:
            return True
    return False


def check(
    claim: Claim, extraction: Extraction, clearance: Clearance, policy: PolicyConfig
) -> bool:
    """True only if the evidence is complete and nothing contradicts it."""
    if claim.claimed_amount > policy.clearance_limit:
        return False
    evidence = clearance.evidence
    if clearance.flag == "DUP_POSSIBLE":
        return _separate_purchase(claim, extraction, evidence, policy.item_similarity)
    if clearance.flag == "ITEM_AMBIGUOUS":
        return _allowed_category(extraction, evidence, policy)
    if clearance.flag == "ITEM_NEAR":
        return _same_item(claim, extraction, evidence, policy)
    return False
