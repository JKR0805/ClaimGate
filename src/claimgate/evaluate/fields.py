"""Field-level precision, recall and F1 against gold receipts."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field

from claimgate.normalize.money import normalize_money
from claimgate.normalize.text import normalize
from claimgate.schema import Receipt

AMOUNT_FIELDS = ("subtotal", "tax", "service", "discount", "total", "cash", "change")


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def add(self, tp: int, fp: int, fn: int) -> None:
        self.tp, self.fp, self.fn = self.tp + tp, self.fp + fp, self.fn + fn

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        whole = 2 * self.tp + self.fp + self.fn
        return 2 * self.tp / whole if whole else 0.0


@dataclass
class FieldScores:
    fields: dict[str, Counts] = field(default_factory=dict)
    micro: Counts = field(default_factory=Counts)
    exact_total: float = 0.0
    exact_items: float = 0.0
    valid_outputs: float = 0.0
    documents: int = 0

    def as_dict(self) -> dict[str, object]:
        def row(c: Counts) -> dict[str, float]:
            return {
                "tp": c.tp, "fp": c.fp, "fn": c.fn, "precision": round(c.precision, 4),
                "recall": round(c.recall, 4), "f1": round(c.f1, 4),
            }

        return {
            "documents": self.documents,
            "micro": row(self.micro),
            "exact_total": round(self.exact_total, 4),
            "exact_items": round(self.exact_items, 4),
            "valid_outputs": round(self.valid_outputs, 4),
            "fields": {name: row(c) for name, c in self.fields.items()},
        }


def item_bag(receipt: Receipt) -> Counter[tuple[str, int | None]]:
    return Counter((normalize(i.name), normalize_money(i.price)) for i in receipt.items)


def _compare(gold: int | None, predicted: int | None) -> tuple[int, int, int]:
    if gold is None:
        return (0, 0, 0) if predicted is None else (0, 1, 0)
    if predicted is None:
        return 0, 0, 1
    return (1, 0, 0) if gold == predicted else (0, 1, 1)


def score(
    golds: Mapping[str, Receipt], predictions: Mapping[str, Receipt | None]
) -> FieldScores:
    """Every gold receipt counts. A missing or unparseable prediction is an empty one."""
    unknown = set(predictions) - set(golds)
    if unknown:
        raise ValueError(f"predictions without gold: {sorted(unknown)[:3]}")
    result = FieldScores(documents=len(golds))
    result.fields = {name: Counts() for name in (*AMOUNT_FIELDS, "items")}
    with_total = right_total = right_items = valid = 0
    for receipt_id, gold in golds.items():
        prediction = predictions.get(receipt_id)
        valid += prediction is not None
        shown = prediction or Receipt()
        for name in AMOUNT_FIELDS:
            wanted = normalize_money(getattr(gold, name))
            got = normalize_money(getattr(shown, name))
            result.fields[name].add(*_compare(wanted, got))
            if name == "total" and wanted is not None:
                with_total += 1
                right_total += wanted == got
        gold_items, shown_items = item_bag(gold), item_bag(shown)
        shared = (gold_items & shown_items).total()
        result.fields["items"].add(
            shared, shown_items.total() - shared, gold_items.total() - shared
        )
        right_items += prediction is not None and gold_items == shown_items
    for counts in result.fields.values():
        result.micro.add(counts.tp, counts.fp, counts.fn)
    result.exact_total = right_total / with_total if with_total else 0.0
    result.exact_items = right_items / len(golds) if golds else 0.0
    result.valid_outputs = valid / len(golds) if golds else 0.0
    return result
