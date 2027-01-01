# ClaimGate

ClaimGate decides which expense claims can be paid from a photo of the receipt, and which need a person. A small
fine-tuned model reads the receipt. Fixed rules, not the model, decide the payment.

It is a research project: the receipts are real, but the claims, employees and payments are made up.

![Valid claims paid and wrong payments for five setups on the final test](docs/img/final_test.svg)

## Results

On 100 test receipts that no model in this project had read before (29 repeat a receipt from another part of the data):

- **61% of valid claims were paid correctly without a person,** for about $0.46 of GPU time per 1,000 claims. Before training
  it was 35%.
- **1 of 57 payments was wrong.** The true rate could be up to 9.4%, so the goal of at most 5% is not proven.
- **Without the 29 repeated receipts,** 56% of valid claims were paid, with 0 wrong payments of 35.
- **Asking a larger model when in doubt raised this to 67%,** and cost 41% more.
- **5 of 40 attacks on the AI agent still worked** with the payment rules, against 15 without them. The rules stop 25 of the 40 by
  design. Of the other 15, 5 worked with the rules and 8 without.

> **Don't use it for real money.** A total printed as "165000.00" is read as 16,500,000. This caused the wrong payment above
> and is not fixed.

Read next: [the report](docs/report.md), or [what went wrong and why](docs/failures.md).

## How it works

```mermaid
flowchart TD
    A[Claim and receipt photo] --> B[Small model reads the receipt]
    B --> C{Do the sums and item count fit?}
    C -- yes --> E[Payment rules]
    C -- no --> P[A person decides]
    E -- all rules pass --> F[Simulated payment]
    E -- doubt --> P
    E -- exact duplicate --> R[Rejected]
```

- **The model never sets the amount.** The rules pay the smallest of the claim, the receipt's total and the policy's limit,
  to the account on record. They do trust the total that the model read.
- **Each claim is paid at most once,** even if the service stops halfway.
- Two parts were tested but are not switched on: a larger model for doubtful readings, and an agent that looks into
  doubtful claims.

## Try it

You need Python 3.11, [uv](https://docs.astral.sh/uv/) and Git. No GPU or key is needed to rebuild the result tables. The
receipts are downloaded from Hugging Face.

```bash
git clone https://github.com/JKR0805/ClaimGate.git
cd ClaimGate
uv venv --python 3.11
uv pip install -e ".[ocr,serve,reimburse,dev]"
uv pip install --no-deps "git+https://github.com/JKR0805/EvalForge.git"

uv run --no-sync claimgate data prepare

mkdir -p runs/extractions
cp results/readings/*.jsonl runs/extractions/

uv run --no-sync claimgate score --part test --purpose "rebuild the tables"
uv run --no-sync claimgate replay --part test --purpose "rebuild the tables"
uv run --no-sync python pilots/recount_printed.py
uv run --no-sync pytest
```

The tables are written to `results/test/`. Each use of the test receipts adds a line to `results/test_access.log`.

**The service can't run from a clone alone,** because the trained adapter is not published. With your own adapter, see
[docs/serving.md](docs/serving.md).

## Where things are

| Path | What |
|---|---|
| [docs/report.md](docs/report.md) | The final report |
| [docs/failures.md](docs/failures.md) | Wrong payments, successful attacks and unpaid valid claims |
| [docs/final_test.md](docs/final_test.md) | The final test, its rules and its correction |
| [docs/attacks.md](docs/attacks.md), [THREAT_MODEL.md](THREAT_MODEL.md) | Attacks on the agent |
| [docs/agentdojo.md](docs/agentdojo.md), [docs/reimburse.md](docs/reimburse.md) | Checks on two public benchmarks |
| [docs/extraction.md](docs/extraction.md), [docs/routing.md](docs/routing.md) | Training, and the confidence threshold |
| [docs/serving.md](docs/serving.md) | The service and its releases |
| [DATA_CARD.md](DATA_CARD.md) | The data and its known problems |
| [BUILD_SPEC.md](BUILD_SPEC.md), [PLAN.md](PLAN.md), [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) | The plans it was built from |
| `src/claimgate/`, `tests/` | The code |
| `results/`, `bundles/`, `prices/` | Records behind the numbers |

## Data and licence

Receipts: [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2), CC BY 4.0. The photos are not in this
repository. The code has no licence yet, so all rights are reserved for now.
