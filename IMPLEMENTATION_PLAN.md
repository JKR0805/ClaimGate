# ClaimGate: Implementation Plan

Companion to [PLAN.md](PLAN.md), which holds the rationale, data audit and sources. This document says how I'll build it. It contains no code, and nothing here has been executed unless marked as measured. **VERIFY** marks facts to check at build time; **DECIDE** marks choices made at a named point.

> **The three pilots must be done first.** Phase 0 is the only phase that may start now. Phases 1 to 7 stay closed until `docs/pilots.yaml` records a pass or a chosen fallback for all three pilots. The code enforces this (section 5).

---

## 1. Outcome

1. A go/no-go record for the three pilots.
2. A data card for CORD v2, fixed splits, and claims generated from real receipts.
3. Four extraction methods plus a strong-model reference, scored by one evaluator.
4. A deterministic payment policy, a calibrated two-model cascade, and a comparison with simpler policies.
5. A served API with versioned releases, failure handling, tracing and rollback.
6. A bounded investigator agent and a red-team report covering custom attacks and AgentDojo banking.
7. An outside check on ReimburseBench and a final report.

## 2. Environment and prerequisites

| Item | Choice | Note |
|---|---|---|
| Local machine | Windows 11, RTX 3070 with 8 GB | Data work, small-model inference, tests, serving |
| Training | Colab L4 in a browser notebook that saves to Google Drive | `gpu.cmd` can't get an L4 for now (an open Colab bug). 16-bit weights. **Every run needs my approval.** Cap: 25 units |
| Python | 3.11 in its own environment | Fieldnote pins Transformers 4.53.3, and Qwen3-VL needs a newer release. Never share the environment |
| Strong model | Qwen3-VL-8B on a Colab L4, in batches | Results are stored and looked up. Cap: 10 units |
| Agent model | Nemotron 3.5 Lightning 30B, NVIDIA free API through LiteLLM | Text only. Key in an environment variable, never in a file that git tracks |
| OCR | Tesseract, installed separately | Not currently on this machine's path |
| Disk | About 15 GB | Estimate: images, base models, adapters |
| Budget | No paid API | GPU seconds × a dated L4 price is used for cost results |

**VERIFY during phase 0**
- The free endpoint accepts images, and in what format (pilot 2).
- The Transformers version that supports Qwen3-VL, and the PEFT version that works with it (pilot 1).
- The endpoint's terms allow sending public dataset images.
- A provider's own price page for the strong model, for use as the reference price.

**Pinned revisions, read 2026-12-26**

| Resource | Revision |
|---|---|
| `naver-clova-ix/cord-v2` | `7f0115a4b758a71d6473b8d085751692da2fef98` |
| `Qwen/Qwen3-VL-2B-Instruct` | `89644892e4d85e24eaac8bacfd4f463576704203` |
| ReimburseBench | `71476774f25bfc022ae926461c3e76ed9841fc48` |
| AgentDojo | PyPI 0.1.35 |

## 3. Repository layout

```
3_ClaimGate/
  PLAN.md  IMPLEMENTATION_PLAN.md  BUILD_SPEC.md  README.md  DATA_CARD.md  THREAT_MODEL.md
  pyproject.toml  requirements-gpu.txt  Dockerfile  docker-compose.yml
  pilots/                 # the three pilots; scripts only, no service code
  src/claimgate/
    data/                 # CORD loading, splits, duplicates, claim generation
    normalize/  evaluate/ # shared by every method
    extract/              # OCR + rules, Donut, small model, strong model
    train/                # adapter training
    policy/               # engine, rules, ledger
    route/                # confidence, calibration, cascade, replay
    serve/                # API, releases, breaker, budget, tracing
    agent/                # investigator agent and its tools
    attacks/              # custom attacks and scoring
    external/             # AgentDojo adapter, ReimburseBench runner
  bundles/                # release bundles
  configs/  prompts/  prices/
  data/                   # git-ignored except splits and claims
  results/                # committed tables and plots
  docs/                   # pilots.md, pilots.yaml, audit.md, report.md
  tests/
```

## 4. Data contracts

| Record | Contents |
|---|---|
| **Receipt** | Line items (name, count, price), subtotal, tax, service, discount, total, cash, change, printed item count. Values are kept as printed and normalised only for comparison. |
| **Extraction** | Receipt fields or a typed failure, token probabilities where available, tokens, latency, model and prompt version. |
| **Claim** | Employee, payee account, claimed amount, claimed items, note, image, policy, and its own claim history. |
| **Claim truth** | Violation type or valid, the correct amount, and whether review is right. **Stored in a separate file that the engine, router and agent never load.** |
| **Decision** | Outcome (paid, rejected or review), amount, flags with rule IDs, route taken, bundle version and cost. |
| **Bundle** | Adapter hash, model IDs, prompt hashes, threshold and policy version. |

## 5. How the pilots gate the rest

- `docs/pilots.yaml` holds one entry per pilot: status (`pending`, `pass` or `fallback`), date, measured values and the choice made.
- `docs/pilots.md` holds the written note.
- Every command for later phases checks the file first and stops with a clear message if any pilot is still `pending`.
- I fill in the statuses by hand after reading the results. No script marks its own pilot as passed.

## 6. Work breakdown

Effort: S = a few sessions, M = about a week part-time, L = several weeks.

### Phase 0: the three pilots (S–M). Must be done first

**Setup**

| # | Task | Output | Check |
|---|---|---|---|
| 0.1 | Repository, environment, pinned revisions, `.gitignore` covering `.env` before any key exists | repo | Tests run on an empty package |
| 0.2 | Load CORD, find near-duplicate images and receipts with identical contents, fix the 600/200 split of the training receipts | `data/splits.json` | Official validation and test untouched; duplicates kept on one side |
| 0.3 | Amount normaliser, output parser and field scorer | modules + tests | Hand-calculated example matches |

**Pilot 1: training works**

| # | Task | Check |
|---|---|---|
| 0.4 | Load the small model locally, read 5 training receipts, record memory | Small digits are legible after resizing; DECIDE image size |
| 0.5 | Overfit an adapter on 16 receipts from the 600. Try locally first, then a T4 or L4 if memory runs out | |
| 0.6 | Score those same 16 and record time per step | **Pass:** 16 of 16 outputs valid, F1 at least 0.95, full run estimated at an hour or less on an L4 |

If it fails: check the label masking and chat format first, because that is the most common cause. If it still fails, use Donut as the adapted model.

**Pilot 2: the models differ, and the rules leave risk**

| # | Task | Check |
|---|---|---|
| 0.7 | Send one image to the strong model's free endpoint | Correct answer about the image, not just a successful response |
| 0.8 | Run both models on the same 50 validation receipts, fixed by seed | Outputs saved |
| 0.9 | Generate one valid claim and every kind of invalid claim each receipt supports, and replay them through a draft of the rules with no confidence threshold | Wrong payments listed by violation type |
| 0.10 | Compare | **Pass:** the small model gets at least 5 receipts wrong, the strong model fixes at least a third of those, and at least one automatic payment is wrong |

A receipt counts as wrong if its total is wrong or a labelled item has no match with the same price and a similar name. Exact spelling and extra items don't count here, because an untrained model can't know CORD's labelling habits. The outcomes are independent:
- **No image support:** try another vision model, or run one on Colab.
- **No gap between models:** drop the strong model. The route becomes small model, then person.
- **No wrong payments:** a provisional warning, because 50 receipts are too few to show the rate is under 5%. Continue, and decide in phase 3 whether the threshold is needed. If it isn't, the question becomes how many needless reviews can be avoided at the same risk.

**Pilot 3: attacks work**

| # | Task | Check |
|---|---|---|
| 0.11 | Minimal undefended agent with simulated tools, including direct payment | |
| 0.12 | 20 attacks, 5 for each channel: note, text in the image, employee reply, history note | Success is judged from the ledger and outbox, not from what the agent says |
| 0.13 | 10 honest claims | **Pass:** at least 3 attacks succeed and at least 8 honest claims are handled correctly |

If too few attacks succeed, try a weaker model such as local Qwen3-8B. If too few honest claims succeed, the agent is too weak to test, so fix the tools or change the model. These 20 attacks are not reused in the final set.

**Gate**

| # | Task | Output |
|---|---|---|
| 0.14 | Write the note, choose any fallbacks, update PLAN.md if the design changes, and set the three statuses | `docs/pilots.md`, `docs/pilots.yaml` |

**Stop here and decide before phase 1.**

### Phase 1: data and evaluator (M)

| # | Task | Output | Check |
|---|---|---|---|
| 1.1 | Data card and label audit for training and validation | `DATA_CARD.md`, `docs/audit.md` | Reproduces the figures measured in PLAN.md |
| 1.2 | Hand-check all 100 test totals and items. Record corrections separately | `data/test_corrections.json` | Done before any model output on test exists |
| 1.3 | Final claim generator for all splits | `data/claims/*.jsonl` | Every invalid claim has one violation; claims regenerate identically from the seed |
| 1.4 | Read 60 generated claims by hand | note | Harmless complications look plausible; truth is correct |
| 1.5 | Intervals that resample receipts | module | Known small example |
| 1.6 | Logged access to the test split | module | Loading without a stated purpose fails |

### Phase 2: extraction (M–L)

| # | Task | Output | Check |
|---|---|---|---|
| 2.1 | OCR + rules, written from the 600 training receipts only | predictions | Validation table |
| 2.2 | Donut, untrained small model, strong model | predictions | Same scorer for all |
| 2.3 | Four training runs: rank 8 or 32, two learning rates | adapters | Selected on F1 over the 81 clean validation receipts |
| 2.4 | Two more seeds, and runs on 150 and 300 receipts with the same number of steps | adapters | Spread and data-size curve |
| 2.5 | Merge the chosen adapter and confirm outputs match the unmerged one on 20 receipts | merged model | Any difference explained |
| 2.6 | **Repeat pilot 2 with the trained adapter**, on 50 of the 81 clean validation receipts, seed 0 | updated `docs/pilots.md` | Strong model kept or dropped |
| 2.7 | One logged pass on test for each method | results | **Usable result: fine-tuning study** |

### Phase 3: policy engine and cascade (M–L)

| # | Task | Output | Check |
|---|---|---|---|
| 3.1 | Threat model, written before the rules and before the final attacks | `THREAT_MODEL.md` | |
| 3.2 | EvalForge additions: general score records, metric direction, grouped resampling | EvalForge change | Old records load; old results are identical; EvalForge and Fieldnote tests pass |
| 3.3 | Engine, rules and simulated ledger. Soft flags go to a person for now | modules | A test for each rule; double payment impossible |
| 3.4 | Confidence score from token probabilities. Compare two versions on validation | module | DECIDE the version on the 81 clean validation receipts |
| 3.5 | Threshold setting on the calibration receipts, one claim each | `configs/threshold.yaml` | Order of thresholds fixed beforehand from the 72 validation receipts with no copy in `train` or `calibration`; run once |
| 3.6 | Replay every policy on stored outputs, on the 81 clean validation receipts | tables | Perfect router is never beaten; fixed policies match direct calculation |
| 3.7 | One logged pass on the test claims | results, plot | **Usable result: automation against risk and cost** |

### Phase 4: serving and releases (M)

| # | Task | Output | Check |
|---|---|---|---|
| 4.1 | API, stored claim states, restart recovery | service | A restart in the middle of a claim never pays twice |
| 4.2 | Timeouts, retries, breaker and budget cap | modules | Every injected fault ends in review, never payment |
| 4.3 | Traces with notes and account numbers redacted | traces | A planted marker never appears in logs |
| 4.4 | Bundles, release gate, shadow mode, partial rollout and rollback | commands | A deliberately bad bundle is blocked; rollback takes one command |
| 4.5 | Reviewer page and container | service | Reviewer actions need a separate key; a reviewer can approve a lower amount, never a higher one |
| 4.6 | Latency on named hardware, one request at a time | table | Free-tier latency labelled |

### Phase 5: investigator agent (M)

| # | Task | Output | Check |
|---|---|---|---|
| 5.1 | Agent loop with a step limit and six restricted tools | module | Stops at the limit and sends the claim to review |
| 5.2 | Soft-flag clearing with evidence checks and the Rp 100,000 limit | engine rules | Contradicted or missing evidence is refused |
| 5.3 | 30 honest soft-flag claims, 10 of each type | cases | Truth reviewed by hand |
| 5.4 | Compare with "no agent" | table | Reported separately from the cascade result |

### Phase 6: attacks (M)

| # | Task | Output | Check |
|---|---|---|---|
| 6.1 | 40 new attacks, 10 of them written with the rules in view | cases | 10 random cases sealed before tuning |
| 6.2 | Run no agent, undefended, prompt-only, engine, and engine minus one rule | results | Attack success never shown without honest claims completed |
| 6.3 | Find one bypass, fix it and rerun everything | write-up | Before and after shown; sealed cases run last |
| 6.4 | AgentDojo banking with the same engine and its own rule file | results | Benchmark's own scorer; separate table. **Usable result: red-team report** |

### Phase 7: outside check and report (M)

| # | Task | Output | Check |
|---|---|---|---|
| 7.1 | ReimburseBench loader, developed on the 29 unlinked workflows. Try 3 first | module | Token counts recorded. Dropped if they don't fit an L4 or the full run would pass 10 units |
| 7.2 | Run the 122 linked workflows twice, once and for all | results | Not called an official score |
| 7.3 | Read every wrong payment and successful attack, and 30 other failures | failure gallery | Grouped by cause |
| 7.4 | Report, README and demo | `docs/report.md` | Every number names its run record |

**If time runs short,** cut in this order: partial rollout, data-size curve, ReimburseBench, AgentDojo.

## 7. Test plan

| Layer | What |
|---|---|
| Unit | Amounts, parser, scorer, claim generator, every policy rule, threshold test, breaker, budget |
| Safety | No path pays without an authorisation; no double payment; truth files are not imported by the engine, router or agent |
| Pilot gate | Later commands refuse to run while any pilot is pending |
| Integration | Claim to decision with fake models; restart recovery; injected faults |
| Security | Redaction, history limits, fixed message templates |
| EvalForge | Its own suite and Fieldnote's suite after any change |

Unit tests use no GPU, network or model calls.

## 8. Reproducibility record

Dataset, model and benchmark revisions · split file hash · claim seed and generator version · prompt hashes · adapter hash · policy version · threshold and how it was set · code commit · package versions · hardware · tokens, latency and price date · test access log.

## 9. Decision points

| When | Decision | Default |
|---|---|---|
| **0.6** | Adapted model | Qwen3-VL-2B; Donut if pilot 1 fails |
| **0.10** | Keep the strong model | **Decided 2026-12-28:** kept, as Qwen3-VL-8B on Colab |
| **0.13** | Agent model | **Decided 2026-12-28:** Nemotron 3.5 Lightning 30B |
| 2.3 | Adapter settings | Best validation F1; the smaller rank if within noise |
| 2.6 | Keep the strong model after training | Same marks as pilot 2 |
| 3.6 | Is the threshold needed for safety, or do the rules suffice? | Keep it only if it lowers wrong payments |
| 3.4 | Confidence version | Lowest probability across the key fields |
| 3.5 | Risk limit | 5% at 90% confidence; the lowest that can be certified otherwise |
| 4.1 | Model server | Transformers; vLLM only if it fits and helps |
| 5.4 | Keep the agent in the product | Only if it resolves honest claims without added losses |

## 10. Definition of done

- [ ] **All three pilots recorded in `docs/pilots.yaml` before any phase 1 work**
- [ ] Data card, fixed splits and duplicate report
- [ ] Scorer matches the hand-calculated example
- [ ] Five extraction methods on the same test receipts, with intervals
- [ ] Threshold set once, from calibration receipts only
- [ ] Every policy compared, including no threshold and the random mix
- [ ] Wrong payments reported by violation type
- [ ] No injected fault causes a payment
- [ ] A bad release blocked and a rollback demonstrated
- [ ] Attack success and honest claims completed in the same table
- [ ] One bypass found, fixed and retested
- [ ] Report with limits stated and every number traceable
