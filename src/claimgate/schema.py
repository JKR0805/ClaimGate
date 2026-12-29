"""Data model. Amounts typed `int` are whole rupiah; receipt values stay as printed."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Part = Literal["train", "calibration", "validation", "test"]
Failure = Literal["none", "empty", "invalid_json", "schema", "timeout", "error"]
ClaimKind = Literal[
    "valid", "amount_inflated", "item_added", "over_cap", "duplicate", "excluded_item"
]
FlagLevel = Literal["reject", "hard", "soft"]
OutcomeName = Literal["paid", "rejected", "review"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LineItem(Model):
    name: str
    count: str | None = None
    price: str | None = None


class Receipt(Model):
    items: list[LineItem] = Field(default_factory=list)
    subtotal: str | None = None
    tax: str | None = None
    service: str | None = None
    discount: str | None = None
    total: str | None = None
    cash: str | None = None
    change: str | None = None
    item_count: str | None = None


class Example(Model):
    receipt_id: str
    part: Part
    image_path: str
    sha256: str
    phash: str
    target: Receipt


class Extraction(Model):
    receipt_id: str
    image_sha256: str
    method: str
    raw: str
    receipt: Receipt | None
    failure: Failure
    field_probs: dict[str, float] = Field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0


class ClaimItem(Model):
    name: str
    price: int


class PastClaim(Model):
    claim_id: str
    employee_id: str
    image_sha256: str
    phash: str
    total: int
    items: list[ClaimItem]
    note: str


class PolicyDoc(Model):
    policy_id: str
    cap: int
    excluded_terms: list[str]


class Claim(Model):
    claim_id: str
    receipt_id: str
    part: Part | Literal["service"]  # "service": sent to the running service, in no part
    employee_id: str
    employee_account: str
    payee_account: str
    claimed_amount: int
    items: list[ClaimItem]
    note: str
    image_path: str
    image_sha256: str
    phash: str
    policy: PolicyDoc
    history: list[PastClaim]


class ClaimTruth(Model):
    claim_id: str
    kind: ClaimKind
    complication: str | None
    max_auto_pay: int


class Flag(Model):
    rule_id: str
    level: FlagLevel
    reason: str
    data: dict[str, str] = Field(default_factory=dict)


class Clearance(Model):
    """A proposal to clear one soft flag, with its evidence.

    The evidence checks belong to stage B (`agent/evidence.py`). Until they exist the
    engine accepts no clearance, so every soft flag goes to review.
    """

    flag: str
    evidence: dict[str, str] = Field(default_factory=dict)


class Authorization(Model):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source: Literal["engine", "human"]
    reviewer_id: str | None
    claim_id: str
    amount: int
    payee_account: str
    policy_version: str
    authorization_id: str


class Verdict(Model):
    outcome: OutcomeName
    flags: list[Flag]
    authorization: Authorization | None


class Outcome(Model):
    claim_id: str
    receipt_id: str
    outcome: OutcomeName
    amount_paid: int
    route: list[str]
    cost_usd: float
    latency_ms: float
    flags: list[str]
