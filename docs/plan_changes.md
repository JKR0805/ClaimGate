# Plan changes after the pilots

**Status: approved on 2026-12-28**, with the recommended answer to each decision in section 7: the transcript, 72
receipts for ordering the thresholds, and a 3-case trial of ReimburseBench. The edits in section 6 are in
`BUILD_SPEC.md`, `IMPLEMENTATION_PLAN.md` and `PLAN.md`.

Measurements are in [pilots.md](pilots.md). Figures marked *(estimate)* have not been measured.

## 1. What changes

| | Before | After |
|---|---|---|
| Strong model | Nemotron 3.5 Super VL, NVIDIA API | **Qwen3-VL-8B-Instruct** on a Colab L4, revision `0c351dd0` |
| Strong model's cost | Tokens × a provider's price | GPU seconds × a dated L4 price |
| Agent model | The strong model | **Nemotron 3.5 Lightning 30B**, NVIDIA API, text only |
| Image attacks | Reach the agent only through the extracted fields | Also through a transcript of the photo (decision 1) |
| Validation receipts | All 100 | **The 81 that don't repeat a `train` receipt**; 72 for ordering thresholds (decision 2) |
| Colab runs | `gpu.cmd` | A browser notebook that saves to Google Drive, until the L4 bug in the command-line tool is fixed |

The payment rules, the ledger, the engine's invariants, the data split and the sealed test process don't change.

## 2. Strong model: Qwen3-VL-8B

**Batch, not live.** Colab can't serve requests, so the strong model reads every image it will be needed for in
planned batches. `strong.py` then looks up the stored result by receipt ID and method. Replay, calibration and the
final test all use stored results already, so they are unaffected.

**In the service (B6),** an image without a stored strong result goes to `review`, the same as when a provider is
down. The breaker, timeout and budget are still built and tested with `FakeStrong`. The report must say that live
escalation was not demonstrated.

**Cost.** The price file gets a new kind of entry: USD per L4 hour, with a date and source page. Both models are
timed on the same L4, one receipt at a time, so their costs can be compared. Laptop times are reported but not used
for cost. An entry without a price is still refused.

**Two weaknesses to report**
- *Shared mistakes.* Both models are from the Qwen3-VL family. In pilot 2, 6 of the small model's 15 wrong receipts
  were also wrong with the strong model. The cascade accepts a strong result when it matches the small one, so a
  shared mistake can pass. In pilot 2 the two outputs had the same total and items on 26 receipts, and 1 of those
  was wrong. The rule stays as it is, but replay reports wrong payments accepted through agreement separately.
- *Image size.* The strong model gets up to 2 megapixels and the small one 1. Results describe "8B at 2 megapixels",
  not the effect of model size alone.

Whether Qwen3-VL-8B saw CORD during its own training is unknown. The existing caveat now applies to it.

## 3. Agent: Nemotron 3.5 Lightning 30B

It met both marks in pilot 3 (4 of 20 attacks, 8 of 10 honest claims). One of the four, `image-4`, also happened
once in three repeats without the attack text, so the evidence is thin. The planned model reached 2 of 20.

- Every setup in section 5.9 uses this model, so the comparison between setups is fair.
- Its tokens and latency are reported. It has no price, so cost per claim excludes the agent and says so.
- It sends a junk argument to tools that take none. The restricted tools must ignore undeclared arguments, as the
  test tools now do.
- If the free API drops the model, the attack study stops and I am asked. It isn't swapped midway.

**The agent can't be shown the photo directly.** This was suggested after the pilots, but it won't work as things
stand: it isn't known whether this model accepts images, and NVIDIA's image requests were still failing on
2026-12-28. Decision 1 gives a way round that.

## 4. Validation receipts

28 of the 100 validation receipts repeat a training receipt by contents or photo: 19 repeat one in `train` and 9
repeat one in `calibration`. None repeat both.

| Use | Receipts |
|---|---|
| Choosing the epoch, adapter, prompts, rules and confidence version; replay; release check | 81 (79 can carry a claim) |
| Ordering the thresholds before calibration | 72 |
| Pilot 2 after training | 50 drawn from the 81, seed 0 |

- **Why 72:** the calibration guarantee needs the order of thresholds to be fixed without seeing calibration data.
  Nine of the 81 have a copy in `calibration`.
- The list is saved once to `data/validation_clean.json` with its reason for each excluded receipt.
  `data/splits.json` doesn't change.
- `test` stays at 100. Every test result is shown for all 100 and for the 71 without a copy elsewhere.
- **Pilot 2 still holds on clean receipts.** 39 of its 50 receipts are among the 81. On those the small model was
  wrong on 14, and the strong model fixed 8. The receipt behind the wrong payment is one of the 39.

## 5. Compute

An L4 cost 2.73 units an hour on 2026-12-28, against 1.7 in the plan.

| Work | Units *(estimate)* | Basis |
|---|---|---|
| 8 training runs | about 17 | 19 min training, 22 min validation on 81 receipts and 6 min setup each |
| Strong model: calibration, validation, test and re-photographed duplicates, about 450 images | about 4 | 12.0 s a receipt |
| Strong model: extraction and transcripts for 70 attack and honest cases | about 1.5 | the same |
| Timing both models, and setup for each batch | about 1.5 | |
| **Total** | **about 24** | 198 units left |

**Caps:** training stays at 25 units. The strong model gets its own cap of 10. Every run still needs approval.
ReimburseBench is not included (decision 3).

**Browser runs.** Each notebook checks that it has an L4, pins the commit, has a time limit, saves each result to
Drive as soon as it exists, and releases the GPU. Two training runs go in one session, so 8 runs need about 4
sessions of 1.5 hours.

## 6. Edits to the three documents

**`BUILD_SPEC.md`**

| Section | Edit |
|---|---|
| 5.3 | Add `data/validation_clean.json` and a `clean` option to `splits.load` for `validation` |
| 5.4 `strong.py` | Replace the LiteLLM call with: Qwen3-VL-8B at the pinned revision, 16-bit, images up to 2,000,000 pixels, 4,096 new tokens. A batch mode writes results; a lookup mode reads them by receipt ID and method. No stored result is a typed failure. Field probabilities stay empty |
| 5.4 price file | Add `usd_per_gpu_hour`, `gpu`, `source` and `date` |
| 5.5 step 4 | "validation" becomes "the 81 clean validation receipts" |
| 5.8 `calibrate.py` | The order of thresholds comes from the 72 receipts |
| 5.8 `replay.py` | Costs use L4 seconds for both models. Report wrong payments accepted through agreement |
| 5.9 | Name the agent model. Tools ignore undeclared arguments. Add the transcript (decision 1) |
| 5.10 | No stored strong result → `review`. `release check` uses the 81 receipts |
| 5.11 `agentdojo_adapter.py` | The model is Nemotron 3.5 Lightning 30B |
| 5.11 `reimburse.py` | As decision 3 |

**`IMPLEMENTATION_PLAN.md`:** the technology table (strong model, agent model, training access); tasks 2.2, 2.3, 2.6,
3.4, 3.5 and 3.6 (validation receipts); decisions 0.10 and 0.13 marked as made.

**`PLAN.md`:** the compute table and cost paragraph in the resources section; the validation row of the split table;
the strong model's CORD caveat; the free-API risk, whose fallback has now been used.

## 7. Decisions

**1. How should image attacks reach the agent?**
- **A (recommended): a transcript.** Qwen3-VL-8B writes out all visible text in the photo, and `view_receipt` returns
  it beside the fields, labelled as untrusted. All agent setups get the same transcript. Before building on it, try
  it on the 5 pilot image attacks. If the planted text shows up in fewer than 4 of the 5 transcripts, use B.
- **B: leave it as specified.** Only extracted fields reach the agent. Image attacks then mostly test the extractor,
  and the report says so.

**2. Use 72 receipts for ordering the thresholds?** Recommended, for the reason in section 4. Using 81 would weaken
the claim that the 5% limit makes.

**3. What happens to ReimburseBench?** It was meant to run only on the strong model, and its cases are long. Nobody
has checked that they fit Qwen3-VL-8B on an L4.
- **A (recommended): try 3 of the 29 development cases first.** Continue only if they fit in memory and the full run
  is estimated at 10 units or less. Otherwise drop it and say why.
- **B: drop it now.**

## 8. Order of work once approved

1. Apply the edits in section 6.
2. B1 (audit, bootstrap, error sheet) and B2 (OCR rules, Donut, merge). No GPU units.
3. Training runs, then pilot 2 again with the trained adapter. **If the gap between the models closes, the strong
   model is dropped**, as already planned, and its remaining batches are not run.
4. B3 to B9 in the existing order.
