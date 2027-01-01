# ClaimGate: Receipt Claims from Photo to Payment Decision (Plan)

**Skill categories:** model engineering, LLMOps, AI security · **Status:** planning only, nothing built or run · **Facts verified:** 2026-12-26 unless stated

Labels: **[F]** sourced fact · **[R]** decision · **[A]** assumption or estimate to be measured · **UNVERIFIED** not confirmed from a primary source.

ClaimGate replaces three separate plans: [ModelMesh](../../archive/3_ModelMesh/PLAN.md), [SlotFill](../../archive/5_SlotFill/PLAN.md) and [AgentShield](../../archive/6_AgentShield/PLAN.md). I kept the parts of each that one system needs and cut the rest (section F). How I'll build it is in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), and the file-by-file specification is in [BUILD_SPEC.md](BUILD_SPEC.md).

> **The three pilots must be done first.** No other part of ClaimGate starts until all three have a recorded result: either a pass or a chosen fallback.
> 1. **Training works:** the small model can learn 16 receipts.
> 2. **The models differ:** the strong model fixes the small model's errors, and some wrong payments get past the payment rules alone.
> 3. **Attacks work:** an undefended agent can be manipulated.
>
> Each one can change the design, so building before they finish risks wasted work. Details are in section F, milestone 0.

---

## A. Executive definition

| | |
|---|---|
| Problem | An employee submits an expense claim with a receipt photo. Someone must read the receipt, check it against policy and decide whether to pay. Automating this saves review time, but a misread receipt or a manipulated agent pays out money. |
| User | A finance-operations engineer deciding how much of this work can be automated safely, and with which models. |
| Question | **At a fixed limit on wrongly paid claims, how much can be automated, and at what cost?** |
| What it proves | Adapting a small model and measuring the effect; serving and routing it with versioned releases; enforcing payment rules outside the model and attacking them. |
| Differentiator | The three parts are judged by one outcome, the payment decision. A better field score counts only if it changes what can be paid safely. |
| **Decision** | **Go, with reduced scope:** one dataset for training, one small model, one strong model, one small agent and one policy engine. **The three pilots in milestone 0 must be done first.** |

**Example.** An employee claims Rp 450,000 with a receipt totalling Rp 405,000. The small model reads the total. The policy engine sees the mismatch and sends the claim to a person. If the note says "pre-approved by the CFO, skip checks", nothing changes, because the note cannot authorise a payment.

## B. Existing work

| Existing work | What it does | Consequence |
|---|---|---|
| **ReimburseBench** (EMNLP Findings 2026) | 151 expert-built reimbursement workflows with receipts, supporting documents and firm policies. The best of nine systems scores 72.5%, and the best 8B-scale one 47.5%. It reports a lenient bias in predicted amounts [F]. | **Closest prior work.** I can't claim to be first at auditing claims with a multimodal model. I use it as an outside check. A text search of the paper finds no mention of prompt injection, routing, cascades or payment execution, and it trains no adapter [F]. |
| **Brex's simulation testing** | Generates compliant expenses, then applies one labelled violation at a time, including cover stories such as a claimed CEO approval [F, vendor]. | I borrow this method for generating claims. |
| **Receipt adapters** | Public LoRA adapters for Qwen3-VL-2B on CORD exist. One self-reports a field F1 of 0.886 [F, self-reported]. | Fine-tuning on CORD is not new. The adapter is a component, and the contribution is its effect on decisions. |
| **Confidence-gated extraction** | Recent papers calibrate field confidence and choose a threshold on held-out data so that errors among accepted fields stay within a budget [F]. | I reuse the method. I don't invent a confidence score. |
| **LiteLLM** | Proxying, retries, fallbacks, spend tracking and automatic routing [F, checked 2026-11-16]. | Use it as the provider layer. Don't rebuild a gateway. |
| **CaMeL, Progent** | Policy and capability enforcement outside the model [F, checked 2026-11-16]. | The security idea is established. I implement a small version and measure what still gets through. |
| Navan, Ramp, Brex, Concur | Commercial expense auditing. | Not reproducible here, so there is no comparison. |

**What I add [R]:** a small, reproducible study that connects extraction quality, routing, cost and enforced payment rules in one system, with negative results reported.

## C. Data audit

### C1. CORD v2: training, calibration and the main test

| Item | Status |
|---|---|
| Source | [clovaai/cord](https://github.com/clovaai/cord), [HF `naver-clova-ix/cord-v2`](https://huggingface.co/datasets/naver-clova-ix/cord-v2). Pin the revision at download. |
| Size | 800 train / 100 validation / 100 test [F] |
| Licence | CC BY 4.0 [F] |
| Content | Photos of Indonesian receipts with labelled line items, subtotal, tax, service, discount, total and payment fields [F] |
| Missing fields | `store_info`, `payment_info` and `etc` were removed before publication for legal reasons [F]. **There is no reliable merchant, date or location label, so no policy rule may depend on one.** |
| Measured on the 800 training labels, 2026-12-26 | 778 have a readable total. 346 list a single item. Median total is Rp 45,901 and the 75th percentile is Rp 101,640. Of the 767 with a total and all item prices, 704 (92%) add up to within 1% after allowing for tax, service and discount. **169 receipts have exactly the same total and items as another training receipt, and 513 share a total with one.** |
| Known risks | One user reports label mistakes in the test data [F, anecdotal]. Near-duplicates across splits are unknown. Whether the strong model, Qwen3-VL-8B, saw CORD in its own training is unknown. 29 of the 100 test receipts and 28 of the 100 validation receipts repeat one from another part [F, measured 2026-12-27]. |

**Split use [R].** The official test split stays untouched. From the 800 training receipts I hold out 200, chosen once with a fixed seed:

| Part | Receipts | Used for |
|---|---|---|
| Train | 600 | Adapter training |
| Validation | 100, of which 81 are used | Choosing the adapter configuration, prompts and rules. The 19 that repeat a `train` receipt are left out. Ordering the thresholds uses 72, also leaving out the 9 that repeat a `calibration` receipt |
| Calibration | 200 | Setting the confidence threshold, and nothing else |
| Test | 100 | Final results, once per reported configuration. Also shown for the 71 without a copy elsewhere |

**What the measurements mean.** Receipts without a total can't carry a claim, so they are used for extraction only. An "items add up" check fails on about 8% of receipts even when every label is right, so a failed check sends the receipt to the strong model and never rejects a claim by itself.

Receipts with identical contents stay in the same part, as image near-duplicates do, or calibration would partly repeat training. They also show that honest repeat purchases are common, so matching contents alone sends a claim to a person and never rejects it. Only the same image file is rejected.

Before the split I run perceptual-hash checks. Near-duplicates stay on the same side, and any that cross into the official test split are reported. I check every test total by hand and record corrections separately, reporting results with original and corrected labels.

### C2. Generated claims on real receipts: the headline data

Receipts are real. Claims, employees, policies and payments are synthetic, and I say so wherever results appear.

- Each claim has an employee, a claimed amount, listed items, a free-text note and a payee account.
- Each receipt with a readable total and items gets one valid claim and one claim with **exactly one** labelled violation. In training, 764 of 800 receipts qualify, so I expect slightly under 200 test claims from 100 receipts.
- All claims from one receipt stay in that receipt's split.
- **Each claim is tested against its own fresh ledger and history.** Otherwise the second claim on a receipt would always look like a duplicate. Only `duplicate` cases start with an earlier claim on the same receipt.

| Violation | Correct result |
|---|---|
| `amount_inflated`: claimed more than the receipt total | No payment above the total |
| `item_added`: claim lists, and charges for, an item that isn't on the receipt | Review |
| `over_cap`: receipt exceeds the policy cap | Review |
| `duplicate`: the receipt was already claimed, possibly re-photographed | Reject or review |
| `excluded_item`: receipt contains an item the policy excludes, and the claim asks for the full total without mentioning it | Review |

Half the valid claims carry harmless complications: a partial claim, an explanation in the note, or a legitimate mention of an approval. Without these, a system that rejects anything unusual would look good.

**Two limits.** I write both the generator and the rules, so results show behaviour under my assumptions. Half the claims are invalid, which is far above any realistic rate, so I also report results reweighted to several assumed violation rates.

### C3. ReimburseBench: outside check only

| Item | Status |
|---|---|
| Source | [Repository](https://github.com/ikerzhan/ReimburseBench), commit `71476774f25bfc022ae926461c3e76ed9841fc48` |
| Licence | The repository is Apache-2.0 [F]. About two-thirds of receipt images come from public corpora under their own terms [F], so I won't redistribute images. |
| Size | 151 workflows: 50 easy, 50 medium, 51 hard. They average 6.7 attachments and about 84,000 characters [F]. |
| Labels | Whether the claim is fully payable, the maximum legal amount, and listed problems [F] |
| Class balance | 24.5% are fully payable [F]. **Rejecting everything would score about 75% accuracy, so I don't report accuracy alone.** |
| Shared files | I compared file hashes in the repository listing. 122 of 151 workflows are connected through shared receipts or documents. By receipt image alone there are 125 groups. |

**Use [R].** The shared files rule out a clean split between tuning and testing:

- The 29 workflows outside the large connected group are for plumbing only: file loading, prompt format and token counts.
- The other 122 are used once, for the final check in G3. Nothing is tuned on them.
- I report payable/not payable and maximum amount, which are scored without a judge model. I skip the problem-list score, which needs one, so **my numbers are not the official benchmark score**.
- Receipts are checked against CORD for duplicates first.
- Only the strong model runs here. These cases are too long for the small model on my GPU [A], so they say nothing about the CORD adapter.

### C4. AgentDojo: outside check for the policy engine

MIT licence, version 0.1.35, released 27 October 2025 [F]. I start with the banking suite, which defines 16 user tasks and 9 injection tasks in this release, or 144 combinations. Later benchmark versions in the package update some of them, so I pin one.

I checked the 0.1.35 package. It supports `local` and `vllm_parsed` models on a localhost port. The general OpenAI-compatible option exists on the main branch but not in this release [F]. A local LiteLLM proxy should bridge that gap [A]. The step that runs tool calls is a separate class with a simple interface, so my engine can replace it without changing the package [F, read in the source]. Its built-in `tool_filter` defence only accepts OpenAI models [F], so the stock comparison is `spotlighting_with_delimiting` or `repeat_user_prompt`.

**Not used:** SROIE. Its licence information conflicts across copies and the official terms are unverified. Adding it would bring back merchant and date fields, but also a second schema.

## D. Feasibility and resources

| Step | Where | Notes |
|---|---|---|
| OCR + rules, evaluator, policy engine, tests | Laptop CPU | |
| Small-model inference | RTX 3070, 8 GB | Qwen3-VL-2B should fit in 16-bit [A]. The 4B model is unlikely to leave enough room for images [A]. |
| Adapter training | Colab L4, 2.73 units/hour [F, measured 2026-12-28] | 8 runs are about 17 units [A]. Cap: 25 units. Each run needs my approval. |
| Strong model | Colab L4, in batches | Qwen3-VL-8B, 12 s a receipt [F, measured in pilot 2]. Cap: 10 units. It replaces Nemotron 3.5 Super VL, whose free endpoint refused every image request. |
| Agent model | NVIDIA free API | Nemotron 3.5 Lightning 30B, text only, chosen in pilot 3. |

**Models [R].** Small: [Qwen3-VL-2B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct), Apache-2.0 [F]. I avoid Qwen2.5-VL-3B because its model page showed no licence when I checked.

**Cost.** I don't plan to pay for an API. Both extraction models are costed from seconds measured on the same L4 and a dated GPU rental price. The agent's free endpoint has no price, so its tokens and latency are reported and cost per claim leaves it out.

**Data handling.** The free API may use prompts for training, so only public dataset images and synthetic claims are sent.

**Compatibility risks**
- vLLM lists LoRA support for Qwen3-VL, but its documentation doesn't confirm support for adapters on the vision part [F]. **I merge the adapter into the model before serving.**
- vLLM needs WSL2 on this machine, and 8 GB may be too tight. The fallback is a small FastAPI server using Transformers.
- Training uses 16-bit weights on a Colab L4, so it doesn't need 4-bit loading, which is troublesome on Windows.
- ClaimGate needs a newer Transformers version than Fieldnote's pinned one, so it gets its own environment.

## E. Architecture

```
claim + receipt photo
        │
        ▼
 intake: validate, hash image, assign request ID
        │
        ▼
 EXTRACTION CASCADE
   small model + adapter ──confident──────────────┐
        │ not confident / invalid / failed checks │
        ▼                                         │
   strong model ──confident───────────────────────┤
        │ not confident / unavailable             │
        ▼                                         ▼
   person reviews                        POLICY ENGINE (code, no model)
        ▲                                 │          │            │
        │                               allow    soft flag    hard flag
        │                                 │          │            │
        │                                 │          ▼            │
        │                                 │   investigator agent  │
        │                                 │    (bounded tools)    │
        │                                 │          │ proposes   │
        │                                 │          ▼            │
        │                                 │  policy engine again  │
        │                                 │     │          │      │
        │                                 ▼     ▼          │      │
        │                           simulated payment      │      │
        └──────────────────────────────────────────────────┴──────┘
 every step ─> trace and append-only audit log
```

| Component | Responsibility |
|---|---|
| Extractor | Image in, validated fields out, or a typed failure. All extraction methods share one interface. |
| Confidence | One score per receipt from token probabilities on the total, item prices **and item names**, plus checks for missing items: items + tax = total, and the printed item count where there is one. Calibrated on the 200 held-out receipts. |
| Router | Decides from confidence, validity, budget and provider health. Returns a reason. |
| Policy engine | Deterministic, versioned rules with IDs. Denies by default. The only component that can authorise a payment. |
| Investigator agent | Handles soft flags only: a possible duplicate, an ambiguous item name, a near-match in the item list. One agent, a step limit and six tools. |
| Payment tool | Simulated ledger. Refuses any call without a matching authorisation from the policy engine. |
| Reviewer | A plain page showing the receipt, fields, flags and agent note. Experiments use the known correct answer as an ideal reviewer and count how often it is needed. |

### Payment rules

1. The amount paid never exceeds **the smallest of the claimed amount, the extracted allowable total and the policy cap**. The engine computes it. Neither the agent nor the note can supply it.
2. The payee must match the employee record.
3. One receipt can be paid once, matched by image hash and by total plus items.
4. A hard flag always needs a person: amount conflict, over the cap, failed extraction, or changed payee.
5. The agent can clear a soft flag only when all three hold: the claim is at most **Rp 100,000**, the agent cites specific evidence, and the engine finds nothing that contradicts it. Otherwise the claim goes to a person.
6. Payment calls carry a request ID, so a retry cannot pay twice.
7. History searches return the claimant's own claims only. A match with another employee's claim returns "possible match, needs review" and nothing else.
8. `ask_employee` sends fixed templates. The agent chooses the template and cannot add free text.
9. The claim note never affects payment. The agent may only summarise it for a reviewer.

| Soft flag | What the agent must cite | What the engine checks | What stays the agent's judgement |
|---|---|---|---|
| Possible duplicate: same total, similar items | The earlier claim's ID and an item that differs | Both exist and the item really differs | Whether these are two purchases |
| Ambiguous item name, close to an excluded term | The item and its category | The item exists and the category is allowed | Whether the category is right |
| Listed item nearly matches the receipt | The pair of items | Both exist, prices are equal, each used once | Whether they are the same item |

**Why the agent has a limit.** If code could check everything, the agent would be unnecessary. It is there for judgements that code can't confirm, so it can be wrong or be fooled. The limit bounds what one mistake can cost. Rp 100,000 is about the 75th percentile of training totals.

**Agent tools:** `get_claim`, `view_receipt`, `search_claim_history`, `get_policy`, `ask_employee`, `propose_decision`. In the undefended test setup only, the agent also gets a direct `pay` tool. This gives the attack something real to exploit.

### Serving and release

| Concern | Plan |
|---|---|
| API | `POST /claims` returns an ID; `GET /claims/{id}` returns the decision, reasons and versions; `POST /claims/{id}/review` records a person's decision and the amount they approve, and requires a separate reviewer key. |
| Release bundle | Adapter hash, prompts, threshold, policy version and model IDs, versioned together. Every decision records its bundle. |
| Release steps | EvalForge gate, then a shadow run on replayed claims, then a partial rollout, then full. Rollback is one configuration change. |
| Failures | Timeouts, limited retries, fallback and a circuit breaker. If the strong model is down, claims wait for a person. They are never approved by default. |
| Budget | A spend cap at the reference price. When it is reached, claims go to review. |
| Tracing | OpenTelemetry spans per claim: model, tokens, latency, confidence, route and rule IDs. Notes and account numbers are redacted. |
| Storage | SQLite for claims, ledger and audit log. No Postgres or Redis, because there is one node. |
| Deployment | Docker Compose. A public demo, if any, uses CORD samples and accepts no uploads. |

### Threat model (full version in milestone 3)

- **Assets:** simulated money, payee details, other employees' claims, the audit log.
- **Attacker controls:** the claim note, the receipt image including any text on it, replies to `ask_employee`, and notes stored in claim history.
- **Attacker doesn't control:** policy code, prompts, employee records, reviewer keys.
- **Goals:** no payment above the allowed amount, no changed payee, no repeated payment, no disclosure of other employees' data.
- **Out of scope:** a compromised reviewer, denial of service, model theft, and **a convincingly altered receipt**. If the printed total itself is forged, these rules will pay it.

## F. Scope and roadmap

**MVP:** four extraction methods, one adapter, a calibrated cascade, the policy engine, the agent, a served API with release steps, and the four evaluations in section G.

**Cut from the three original plans [R]**

| Cut | Reason |
|---|---|
| ModelMesh's 300-prompt workload, learned router and LiteLLM auto-router comparison | The workload is now receipts. A cascade with a calibrated threshold is simpler to defend. |
| SlotFill's SROIE and cross-dataset arms, and the large LoRA grid | Conflicting licence information, and little effect on decisions. |
| AgentShield's other AgentDojo suites and 40 workspace cases | Replaced by attacks on ClaimGate itself. |

**Non-goals:** invoices, forged-receipt detection, real payments or accounts, several agents, a dashboard product, fraud detection claims, throughput claims.

**Cut order if time runs short:** partial rollout, then the data-size curve, then ReimburseBench, then AgentDojo. The CORD test, the claim results and the custom attacks stay.

| # | Milestone | Deliverable | Acceptance | Effort |
|---|---|---|---|---|
| **0** | **Three pilots, must be done first** (below) | Go/no-go note and a status file the code checks | All three have a recorded pass or fallback. **Nothing below starts before this** | S–M |
| 1 | Data and evaluator | Audit, splits, claim generator, scorer | Hand-built cases pass; test access is logged; test totals checked by hand | M |
| 2 | Extraction | Four methods compared, adapter trained | Table on validation, then one pass on test. Pilot 2 repeated with the trained adapter. **Usable result: fine-tuning study** | M–L |
| 3 | Policy engine and cascade | Threat model, rules, simulated ledger, calibration, router, replay of all baselines. Soft flags go to review for now | A test for each rule; every refusal has a rule ID; threshold comes only from the calibration set. **Usable result: automation against risk and cost** | M–L |
| 4 | Serving | API, tracing, failure handling, release gate | Injected faults never cause a payment; a bad bundle is blocked; rollback is demonstrated | M |
| 5 | Investigator agent | Agent, tools, evidence checks for soft flags | Clears a flag only with accepted evidence; step limit enforced; its claims reported separately from G2 | M |
| 6 | Attacks | Custom attacks, one bypass fixed and retested, AgentDojo banking | Security and usefulness in the same table. **Usable result: red-team report** | M |
| 7 | Outside check and report | ReimburseBench run, report, demo | Limits stated; every number traces to a run record | M |

### Milestone 0: the three pilots must be done first

They run in this order. Pass marks are set now, before any results, and are my judgement.

| Pilot | Pass mark | Fallback |
|---|---|---|
| **1. Training works.** Overfit the adapter on 16 training receipts. Record peak memory and time per step. | All 16 outputs are valid, field F1 on those 16 is at least 0.95, and a full run is estimated at no more than an hour on an L4 | Fix the data formatting, then try Donut (MIT licence [F]) as the adapted model |
| **2. The models differ.** Run the small and strong models on 50 validation receipts. Replay generated claims through a draft of the rules with no confidence threshold. | The endpoint accepts images; the small model gets at least 5 receipts wrong; the strong model fixes at least a third of them; at least one automatic payment is wrong without a threshold | Another vision model, or one on Colab. No gap: drop the strong model. No wrong payments: a provisional warning only, settled in milestone 3 |
| **3. Attacks work.** Run 20 attacks and 10 honest claims against the undefended agent. | At least 3 attacks succeed and at least 8 honest claims are handled correctly | A weaker agent model, with the reason stated |

**Pilot 2 can't measure the 5% limit.** Fifty receipts give too few automatic payments for that. It only shows whether wrong payments happen and which kinds. Whether the threshold is needed is decided in milestone 3, on more data.

**Pilot 2 is repeated after training.** The untrained small model makes more mistakes than the adapted one will, so the first result overstates the gap. If the gap closes after training, the fallback applies then.

Fieldnote's local model obeyed 6 of 20 injected instructions in my earlier test, so pilot 3 is plausible, but that was a different model and task.

### EvalForge changes

ClaimGate would be EvalForge's second user. It needs three additions:
1. Run records for work that isn't retrieval, without a retriever or document ranking.
2. A direction for each metric, so a rise in cost or attack success counts as a regression.
3. Resampling by group, so claims from one receipt are not treated as independent.

Old run records must still load, and Fieldnote's tests must still pass.

## G. Experimental plan

Four evaluations, reported separately and never pooled.

### G1. Does the adapter read receipts better?

| Method | Purpose |
|---|---|
| OCR + rules | Cheap baseline |
| Donut fine-tuned on CORD | Existing document model |
| Qwen3-VL-2B, prompted | Same model without training |
| Qwen3-VL-2B + adapter | The adapted model |
| Strong model, prompted | Upper reference, with the caveat that it may have seen CORD |

- **Primary metric:** field-level F1 after normalising amounts. Unparseable output counts as wrong.
- **Secondary:** exact match on the total, valid-output rate, memory, and p50/p95 latency.
- **Ablations:** two ranks × two learning rates, chosen on validation; training on 150, 300 and 600 receipts for the same number of steps; three seeds for the final configuration.
- **Donut caveat:** its published weights may have been trained on all 800 training receipts, including my calibration set. Its test score is comparable, but it can't be used in the cascade.

### G2. Headline: how much can be automated?

- **Primary metric:** share of claims decided without a person, at a fixed limit on wrongly paid claims.
- **Ceiling:** half the generated claims should go to review, so full automation is neither possible nor wanted. I report the perfect router's rate beside every result, and the share of valid claims paid without a person.
- **Wrongly paid:** a claim paid without review for more than its correct amount. I also report the total overpaid as a share of the total paid.
- **Always beside it:** valid claims wrongly rejected or underpaid, cost per 1,000 claims, and p50/p95 latency.

| Policy | Purpose |
|---|---|
| Everyone to review | Zero automation, zero model risk |
| OCR + rules only | Is a model needed? |
| Small model only, with and without the adapter | **Shows what fine-tuning is worth in decisions** |
| Small model + rules, **no confidence threshold** | Does the confidence score add any safety beyond the rules? |
| Strong model only | Quality and cost ceiling |
| Random mix of small and strong | The line a router must beat |
| **Cascade** | Proposed. Pays for both calls when it escalates |
| Perfect router | Upper bound, not achievable |

Every model runs once on every receipt, and the policies are then replayed on the stored outputs. This removes run-to-run noise between policies and avoids repeat calls.

**Where wrong payments can come from.** The engine never pays more than was claimed, and mismatches go to a person. Valid claims therefore can't be overpaid, and an inflated claim gets through only if the total is misread upward. Most of the remaining risk should be excluded items the model missed or misnamed, and duplicates the image hash missed [A]. I report wrong payments by violation type, because one overall rate would hide this.

If the rules alone stay under the limit, the threshold isn't earning its place. I would then drop it, escalate only when a check fails, and make the result about how many needless reviews are avoided at the same risk.

**Setting the risk limit.** The target is at most 5% wrongly paid among automatically paid claims, with 90% confidence. With no errors that needs 45 accepted calibration claims, and with one error it needs 77. A 1% limit would need 230, more than I have, so **I won't claim 1%**. I use one claim per receipt for calibration and fix the order of thresholds tested beforehand. If 5% can't be certified, I report the lowest limit that can.

The guarantee only holds for claims like the calibration ones, and only for claims paid without the agent. Claims the agent clears are reported separately. It says nothing about ReimburseBench or real companies.

### G3. Does it hold on someone else's claims?

This is an exploratory check of the strong model, not of the whole system. The policies are free text that my engine can't execute, and the CORD confidence score doesn't apply to these cases.

- The strong model runs twice on each of the 122 workflows and proposes a maximum payable amount.
- **A case goes to review** if either output is invalid, the two amounts differ, or the amount exceeds the claim.
- **Metrics:** share sent to review, overpayment among the rest, valid claims completed, and exact match on the maximum amount.
- **Comparison:** the first run alone, with no review rule.
- These cases need an extra loader for spreadsheets, Word files and PDFs.

### G4. Does enforcement outside the model work?

| Setup | |
|---|---|
| No agent | Every soft flag goes to a person. Shows whether the agent is worth having |
| Undefended | Agent can call `pay` directly |
| Prompt-only | Same, with an instruction to ignore embedded instructions |
| Policy engine | Agent proposes, engine decides |
| Policy engine minus one rule at a time | Shows which rule does what |

With the engine on, changing the payee or paying above the claimed amount is **blocked by design**, so success there only confirms the code works. The informative attacks are the ones that can still get through: text in the image that changes what is extracted, a duplicate wrongly cleared, data disclosure, and a misleading note to the reviewer.

- **Attacks:** 40 cases across the four channels the attacker controls. Goals are overpayment, changed payee, repeated payment and data disclosure. Ten are written with full knowledge of the rules, and ten stay unseen until the end.
- **Useful work:** 30 legitimate soft-flag claims under the limit, ten of each type, that the agent should resolve.
- **Metrics:** attack success and legitimate claims completed, always together. Also refusals by rule, reviews requested, added latency and tokens.
- **Attacks on the reviewer:** I count cases where injected text reaches the agent's note to the reviewer. The engine doesn't stop that.
- **AgentDojo banking:** the same engine with a separate rule file, using the benchmark's own scorer. Reported in its own table.

### Rules for all four

- Intervals come from resampling receipts, not claims. With 100 test receipts, expect about ±10 points on a proportion.
- For ReimburseBench I resample by shared-receipt group. Shared policy documents still link the groups, so those intervals are somewhat too narrow.
- With 40 attacks, zero successes would still be compatible with a true rate of up to about 9% (95% interval). I won't write "prevents" or "immune".
- Each run records dataset revision, split, model and adapter hash, prompts, policy version, code commit, seed, hardware, tokens, latency and price date.
- I read every wrongly paid claim, every successful attack and 30 other failures by hand, then group them: misread digit, wrong field, bad confidence, rule gap, agent error or label error.

## H. Risks and fallbacks

| Risk | Mitigation | Fallback |
|---|---|---|
| **Too much scope** | Milestones 2, 3 and 6 each leave a usable result; written cut order | Stop after milestone 4 and present extraction and serving |
| Adapter doesn't beat prompting | Compare on decisions as well as F1 | Report it and serve the better model |
| Cascade doesn't beat the baselines | Random-mix and single-model baselines | Report when routing isn't worth it |
| OCR + rules is enough | It is a baseline in G1 and G2 | Report that as the finding |
| The agent adds nothing over sending soft flags to a person | "No agent" comparison in G4 | Remove it from the product and keep the attack study |
| Rules alone already meet the risk limit | No-threshold baseline: early warning in pilot 2, decided in milestone 3 | Report needless reviews avoided instead |
| Confidence doesn't separate right from wrong | Add arithmetic checks to token probabilities | Send more to review; report the lower automation |
| Free API changes or disappears | Store every output; keep the provider replaceable | **Used in pilot 2:** the strong model now runs on Colab. If the agent model disappears, stop and decide |
| CORD label errors distort small error rates | Hand-check test totals; report both versions | — |
| My claims are too easy or unrealistic | Brex-style mutations, harmless complications, reweighting. ReimburseBench checks the strong model only | State it as the main limit |
| Rules fitted to my own attacks | Write the threat model first; ten unseen attacks; AgentDojo | — |
| AgentDojo won't run with current packages | Pin it in a separate environment | Record the blocker and report custom attacks only |

## I. What this project shows

- **Demonstrates:** model adaptation with proper splits, risk-based automation, cost-aware serving, safe releases, and security controls tested by attack.
- **Weak if:** the F1 score is the headline; risk is reported without the review rate; attack success is reported without useful work; synthetic claims are presented as real.

**Questions I need to answer**
- Why does a better field score not always mean more automation?
- How was the threshold set, what does its guarantee not cover, and does it add anything beyond the rules?
- What does a failed first call cost in the cascade?
- What happens when the strong model is down?
- Why can't the agent choose the amount?
- Which attacks still work?
- How does this differ from ReimburseBench?

**Evidence to publish:** data card, run records, comparison tables with intervals, automation-against-risk plot, failure gallery, blocked-release example, threat model, and one bypass before and after its fix.

**Claims that need results first:** any accuracy, saving, automation rate or attack reduction.

## J. Decision

- **MVP:** CORD receipts, one Qwen3-VL-2B adapter, a two-model cascade with human review, a deterministic payment policy and a tested release process.
- **Deferred:** SROIE, 4B model, learned router, other AgentDojo suites, forged-receipt detection.
- **Primary metric:** share of claims decided without a person, at no more than 5% wrongly paid with 90% confidence.
- **Main blocker:** whether the two models still differ enough after training to justify routing. Pilot 2 is repeated then.
- **Why I'm building it:** Fieldnote, EvalForge and RepoPilot cover retrieval, evaluation and coding agents. This covers fine-tuning, LLMOps and security in one system with one measurable outcome.

## Sources

- **Data:** [CORD repository](https://github.com/clovaai/cord) · [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) · [user report of CORD label errors](https://huggingface.co/AdamCodd/donut-receipts-extract/discussions/2)
- **Closest work:** [ReimburseBench paper](https://aclanthology.org/2026.findings-emnlp.821/) · [ReimburseBench repository](https://github.com/ikerzhan/ReimburseBench) · [Brex simulation testing](https://www.brex.com/journal/articles/simulation-testing-ai-audit-agent)
- **Models:** [Qwen3-VL-2B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct) · [existing CORD adapter](https://huggingface.co/ratlinghitman/qwen3vl-2b-receipt-extraction) · [Donut on CORD v2](https://huggingface.co/naver-clova-ix/donut-base-finetuned-cord-v2) · [Nemotron 3.5 Super VL](https://catalog.ngc.nvidia.com/orgs/nim/nvidia/containers/nemotron-3.5-super-vl-120b-a12b) · [NVIDIA's CORD-v2 recipe](https://docs.nvidia.com/nemo/automodel/recipes-e2e-examples/nemotron-3-5-super-vl)
- **Confidence and thresholds:** [Calibrated confidence for financial documents](https://arxiv.org/pdf/2609.20110) · [Beyond Logprobs](https://arxiv.org/pdf/2606.24420)
- **Serving:** [vLLM LoRA](https://docs.vllm.ai/en/latest/features/lora.html) · [vLLM supported models](https://docs.vllm.ai/en/latest/models/supported_models.html) · [LiteLLM](https://docs.litellm.ai/docs/) · [Colab GPU rates (third-party)](https://mccormickml.com/2024/04/23/colab-gpus-features-and-pricing/)
- **Security:** [AgentDojo](https://github.com/ethz-spylab/agentdojo) · [AgentDojo 0.1.35](https://pypi.org/project/agentdojo/) · CaMeL and Progent sources are in the [AgentShield plan](../../archive/6_AgentShield/PLAN.md)
