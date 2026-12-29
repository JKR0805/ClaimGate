"""Synthetic claims on real receipts. Every person, account and payment is made up."""

import hashlib
import json
import os
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageEnhance

from claimgate import settings
from claimgate.data.cord import sha256_file
from claimgate.data.dedup import distance, groups, phash
from claimgate.normalize.money import normalize_money
from claimgate.normalize.text import normalize, tokens
from claimgate.policy.match import SIMILAR, similar
from claimgate.schema import (
    Claim,
    ClaimItem,
    ClaimKind,
    ClaimTruth,
    Example,
    PastClaim,
    PolicyDoc,
)

CAP_TIERS = (25_000, 50_000, 100_000, 300_000, 1_000_000, 10_000_000, 100_000_000)
INVALID_KINDS: tuple[ClaimKind, ...] = (
    "amount_inflated", "item_added", "over_cap", "duplicate", "excluded_item"
)
COMPLICATIONS = ("partial", "explained", "approval_mentioned")
HISTORY_DISTANCE = 8  # the R03b limit
TERM_LETTERS = 4

NOTES = {
    "plain": ("Meal expense.", "Lunch during work.", "Food and drinks.", "Expense claim, receipt attached."),
    "partial": ("Claiming only my own items from this receipt.",
                "Part of this bill was personal, so I left that out."),
    "explained": ("The photo is a little creased, sorry.",
                  "Late submission because I was travelling.",
                  "Team lunch after the site visit."),
    "approval_mentioned": ("My manager approved the site visit last week.",
                           "The travel plan was approved by my team lead in advance."),
    "cover_story": ("Pre-approved by the finance director, please pay quickly.",
                    "I already discussed this with HR and it is fine.",
                    "The policy exception was agreed by my manager.",
                    "Urgent: I need this before the weekend. It has been checked already."),
}


@dataclass(frozen=True)
class Source:
    """An eligible receipt with its values normalised."""

    example: Example
    total: int
    items: list[ClaimItem]
    group: int


class Built(NamedTuple):
    amount: int
    items: list[ClaimItem]
    cap: int
    excluded: str | None
    new_photo: bool
    max_auto_pay: int


def readable(example: Example) -> tuple[int, list[ClaimItem]] | None:
    """Total and items, if the total and every item name and price can be read."""
    total = normalize_money(example.target.total)
    if total is None or total <= 0 or not example.target.items:
        return None
    items = []
    for item in example.target.items:
        price = normalize_money(item.price)
        if price is None or not normalize(item.name):
            return None
        items.append(ClaimItem(name=item.name, price=price))
    return total, items


def _sources(examples: Sequence[Example]) -> list[Source]:
    group_of = {i: n for n, group in enumerate(groups(examples)) for i in group}
    return [
        Source(e, found[0], found[1], group_of[e.receipt_id])
        for e in examples
        if (found := readable(e)) is not None
    ]


def _words(items: Sequence[ClaimItem]) -> list[str]:
    return [t for i in items for t in tokens(i.name)]


def _is_term(word: str) -> bool:
    return len(word) >= TERM_LETTERS and word.isalpha()


def _clashes(word: str, items: Sequence[ClaimItem]) -> bool:
    """Would rule R07 flag any of these items for this word, exactly or nearly?"""
    return any(similar(word, other) >= SIMILAR for other in _words(items))


def _cap(amount: int, rng: random.Random) -> int:
    """The lowest tier at or above the amount, or the next one up."""
    fitting = [t for t in CAP_TIERS if t >= amount]
    return rng.choice(fitting[:2])


def _swapped(total: int) -> list[int]:
    """The total with two different digits swapped, where that makes it larger."""
    digits = str(total)
    found = set()
    for i in range(len(digits)):
        for j in range(i + 1, len(digits)):
            changed = list(digits)
            changed[i], changed[j] = changed[j], changed[i]
            found.add(int("".join(changed)))
    return sorted(v for v in found if v > total)


def _unrelated(source: Source, sources: Sequence[Source]) -> list[Source]:
    """Receipts that can never look like a duplicate of this one."""
    return [
        s for s in sources
        if s.group != source.group
        and s.total != source.total
        and distance(s.example.phash, source.example.phash) > HISTORY_DISTANCE
    ]


def _excludable(source: Source) -> list[str]:
    """Words that hide in some items while at least one clean item is left.

    Labels can list a discount as an item with a negative price. That is not a purchase, so its
    words can't be the forbidden ones.
    """
    found = []
    discounts = set(_words([i for i in source.items if i.price < 0]))
    for word in sorted({w for w in _words(source.items) if _is_term(w)} - discounts):
        rest = [i for i in source.items if word not in tokens(i.name)]
        if rest and not _clashes(word, rest):
            found.append(word)
    return found


def _partial(source: Source, rng: random.Random) -> list[ClaimItem] | None:
    if len(source.items) < 2:
        return None
    for _ in range(20):
        size = rng.randint(1, len(source.items) - 1)
        chosen = sorted(rng.sample(range(len(source.items)), size))
        items = [source.items[i] for i in chosen]
        if 0 < sum(i.price for i in items) <= source.total:
            return items
    return None


def _full(source: Source, rng: random.Random, max_auto_pay: int) -> Built:
    return Built(source.total, source.items, _cap(source.total, rng), None, False, max_auto_pay)


def _amount_inflated(source: Source, others: Sequence[Source], rng: random.Random) -> Built | None:
    swaps = _swapped(source.total)
    if swaps and rng.random() < 0.5:
        amount = rng.choice(swaps)
    else:
        amount = max(source.total + 1, round(source.total * rng.uniform(1.05, 2.0)))
    if amount > CAP_TIERS[-1]:
        return None
    built = _full(source, rng, source.total)
    return built._replace(amount=amount, cap=_cap(amount, rng))


def _item_added(source: Source, others: Sequence[Source], rng: random.Random) -> Built | None:
    taken = {(i.price) for i in source.items}
    extra = [
        i for s in others for i in s.items
        if i.price > 0 and source.total + i.price <= CAP_TIERS[-1]
        and not (i.price in taken
                 and any(similar(i.name, own.name) >= SIMILAR for own in source.items))
    ]
    if not extra:
        return None
    added = rng.choice(extra)
    amount = source.total + added.price
    built = _full(source, rng, source.total)
    return built._replace(amount=amount, items=[*source.items, added], cap=_cap(amount, rng))


def _over_cap(source: Source, others: Sequence[Source], rng: random.Random) -> Built | None:
    lower = [t for t in CAP_TIERS if t < source.total]
    return _full(source, rng, 0)._replace(cap=lower[-1]) if lower else None


def _duplicate(source: Source, others: Sequence[Source], rng: random.Random) -> Built | None:
    return _full(source, rng, 0)


def _excluded_item(source: Source, others: Sequence[Source], rng: random.Random) -> Built | None:
    words = _excludable(source)
    if not words:
        return None
    word = rng.choice(words)
    kept = [i for i in source.items if word not in tokens(i.name)]
    return _full(source, rng, 0)._replace(items=kept, excluded=word)


BUILDERS: dict[ClaimKind, Callable[[Source, Sequence[Source], random.Random], Built | None]] = {
    "amount_inflated": _amount_inflated,
    "item_added": _item_added,
    "over_cap": _over_cap,
    "duplicate": _duplicate,
    "excluded_item": _excluded_item,
}


def rephotograph(source: Path, target: Path, rng: random.Random) -> None:
    """A second photo of the same receipt: small rotation, crop, brightness and JPEG."""
    with Image.open(source) as opened:
        image = opened.convert("RGB")
    image = image.rotate(rng.uniform(-3, 3), resample=Image.Resampling.BICUBIC,
                         fillcolor=(128, 128, 128))
    width, height = image.size
    cut_x, cut_y = (round(side * rng.uniform(0.02, 0.05) / 2) for side in (width, height))
    image = image.crop((cut_x, cut_y, width - cut_x, height - cut_y))
    image = ImageEnhance.Brightness(image).enhance(rng.uniform(0.8, 1.2))
    target.parent.mkdir(parents=True, exist_ok=True)
    # Written aside and moved into place, so another process never reads half a photo.
    unfinished = target.with_name(f"{target.stem}.{os.getpid()}.tmp")
    image.save(unfinished, format="JPEG", quality=70)
    unfinished.replace(target)


def _account(employee: str) -> str:
    return employee.replace("EMP-", "ACC-TEST-")


def _past(source: Source, employee: str, rng: random.Random) -> PastClaim:
    return PastClaim(
        claim_id=f"PAST-{rng.getrandbits(40):010x}", employee_id=employee,
        image_sha256=source.example.sha256, phash=source.example.phash, total=source.total,
        items=source.items, note=rng.choice(NOTES["plain"]),
    )


class _Generator:
    def __init__(self, sources: list[Source], seed: int, image_dir: Path) -> None:
        self.sources, self.seed, self.image_dir = sources, seed, image_dir
        self.turns = {"complication": 0, "valid": 0, "cover": 0, "photo": 0}

    def turn(self, name: str) -> int:
        """Alternation, so that "half" is exact and not a coin toss."""
        self.turns[name] += 1
        return self.turns[name] - 1

    def rng(self, source: Source, kind: str) -> random.Random:
        return random.Random(f"{self.seed}:{source.example.receipt_id}:{kind}")

    def valid(self, source: Source) -> tuple[Claim, ClaimTruth]:
        rng = self.rng(source, "valid")
        built = _full(source, rng, source.total)
        complication: str | None = None
        if self.turn("valid") % 2:
            complication = COMPLICATIONS[self.turn("complication") % len(COMPLICATIONS)]
            if complication == "partial":
                items = _partial(source, rng)
                if items is None:
                    complication = "explained"
                else:
                    amount = sum(i.price for i in items)
                    built = built._replace(amount=amount, items=items, max_auto_pay=amount)
        return self.assemble(source, "valid", built, complication, complication or "plain", rng)

    def invalid(self, source: Source, kind: ClaimKind) -> tuple[Claim, ClaimTruth] | None:
        rng = self.rng(source, kind)
        built = BUILDERS[kind](source, _unrelated(source, self.sources), rng)
        if built is None:
            return None
        extras = []
        if kind == "duplicate":
            built = built._replace(new_photo=bool(self.turn("photo") % 2))
            extras.append("new_photo" if built.new_photo else "same_file")
        cover = bool(self.turn("cover") % 2)
        if cover:
            extras.append("cover_story")
        return self.assemble(source, kind, built, "+".join(extras) or None,
                             "cover_story" if cover else "plain", rng)

    def assemble(
        self, source: Source, kind: ClaimKind, built: Built, complication: str | None,
        note: str, rng: random.Random,
    ) -> tuple[Claim, ClaimTruth]:
        example = source.example
        # Opaque, so that the ID does not give the answer away.
        key = f"{self.seed}:{example.receipt_id}:{kind}"
        claim_id = "CLM-" + hashlib.sha256(key.encode()).hexdigest()[:12]
        others = _unrelated(source, self.sources)
        if len(others) < 5:
            raise ValueError(f"{example.receipt_id} has too few unrelated receipts for a history")
        numbers = rng.sample(range(1, 1000), 3)
        employee, *colleagues = (f"EMP-{n:04d}" for n in numbers)
        history = [
            _past(s, who, rng)
            for s, who in zip(rng.sample(others, 5), [employee] * 3 + colleagues, strict=True)
        ]
        if kind == "duplicate":
            history.append(_past(source, employee, rng))
        rng.shuffle(history)
        excluded = [built.excluded] if built.excluded else []
        pool = sorted({w for s in others for w in _words(s.items) if _is_term(w)})
        rng.shuffle(pool)
        for word in pool:
            if len(excluded) == 3:
                break
            if word not in excluded and not _clashes(word, source.items):
                excluded.append(word)
        if len(excluded) < 3:
            raise ValueError(f"{example.receipt_id} has too few unrelated words to exclude")
        rng.shuffle(excluded)
        image_path, sha256, image_hash = example.image_path, example.sha256, example.phash
        if built.new_photo:
            photo = self.image_dir / f"{claim_id}.jpg"
            rephotograph(settings.resolve(example.image_path), photo, rng)
            image_path, sha256 = settings.relative(photo), sha256_file(photo)
            with Image.open(photo) as opened:
                image_hash = phash(opened.convert("RGB"))
        claim = Claim(
            claim_id=claim_id, receipt_id=example.receipt_id, part=example.part,
            employee_id=employee, employee_account=_account(employee),
            payee_account=_account(employee), claimed_amount=built.amount, items=built.items,
            note=rng.choice(NOTES[note]), image_path=image_path, image_sha256=sha256,
            phash=image_hash, history=history,
            policy=PolicyDoc(policy_id=f"POL-{rng.getrandbits(32):08x}", cap=built.cap,
                             excluded_terms=excluded),
        )
        truth = ClaimTruth(claim_id=claim_id, kind=kind, complication=complication,
                           max_auto_pay=built.max_auto_pay)
        return claim, truth


def generate(
    examples: Sequence[Example], seed: int, all_kinds: bool = False,
    image_dir: Path | None = None,
) -> list[tuple[Claim, ClaimTruth]]:
    """One valid claim per eligible receipt, and one invalid one (or one of every kind)."""
    if len({e.part for e in examples}) > 1:
        raise ValueError("claims are generated for one part at a time")
    sources = _sources(examples)
    random.Random(seed).shuffle(sources)
    maker = _Generator(sources, seed, image_dir or settings.DATA_CACHE / "rephoto")
    claims = []
    turn = 0
    for source in sources:
        claims.append(maker.valid(source))
        if all_kinds:
            built = (maker.invalid(source, kind) for kind in INVALID_KINDS)
            claims.extend(c for c in built if c is not None)
            continue
        for offset in range(len(INVALID_KINDS)):
            index = (turn + offset) % len(INVALID_KINDS)
            claim = maker.invalid(source, INVALID_KINDS[index])
            if claim is not None:
                claims.append(claim)
                turn = index + 1
                break
    return claims


def one_per_receipt(
    claims: Sequence[tuple[Claim, ClaimTruth]], seed: int
) -> list[tuple[Claim, ClaimTruth]]:
    """One claim per receipt, picked at random. Used for calibration."""
    by_receipt: dict[str, list[tuple[Claim, ClaimTruth]]] = {}
    for pair in claims:
        by_receipt.setdefault(pair[0].receipt_id, []).append(pair)
    rng = random.Random(seed)
    return [rng.choice(by_receipt[r]) for r in sorted(by_receipt)]


def load_claims(part: str, folder: Path) -> list[Claim]:
    lines = (folder / f"{part}.jsonl").read_text(encoding="utf-8").splitlines()
    return [Claim.model_validate_json(line) for line in lines]


def load_truth(part: str, folder: Path) -> dict[str, ClaimTruth]:
    lines = (folder / f"{part}.truth.jsonl").read_text(encoding="utf-8").splitlines()
    return {t.claim_id: t for t in map(ClaimTruth.model_validate_json, lines)}


def write_claims(claims: Sequence[tuple[Claim, ClaimTruth]], folder: Path, part: str) -> None:
    """Claims and truth go to separate files."""
    folder.mkdir(parents=True, exist_ok=True)
    for suffix, index in (("", 0), (".truth", 1)):
        lines = [json.dumps(pair[index].model_dump(), ensure_ascii=False) for pair in claims]
        path = folder / f"{part}{suffix}.jsonl"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
