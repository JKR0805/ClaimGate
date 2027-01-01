# The final test

> **Correction, 2027-01-01, after the results.** The tables below show no wrong payment with the original labels. Judged by
> the amounts printed on the receipts, every policy made one, 100 times too high. Version 2 fixes this. See
> [Wrong payments by printed amounts](#wrong-payments-by-printed-amounts).

**Everything except "What happened in the runs" and "Results" was written and committed before any model in this project read a test receipt.** The test
labels had been used only to find copies, for the check by hand, and to make the claims.

## What is measured

- **Receipts:** the 100 official CORD test receipts. Every table is also given for the 71 without a copy in another part.
- **Labels:** the original ones, and the same with the 17 receipts corrected by hand. Only totals and items were checked,
  so other fields keep their original labels.
- **Claims** are made with seed 0, once from each set of labels:

| Labels | Receipts with a claim | Without a copy | Claims | New photos of duplicates |
|---|---|---|---|---|
| Original | 92 | 63 | 184 | 10 |
| Corrected | 99 | 70 | 198 | 11 |

- With correct readings, all valid claims in both sets are paid in full and no invalid one is overpaid. So every other
  result comes from reading.
- **The main table is the one with original labels on all receipts,** because the thresholds were set on original labels.
  The other three show whether the conclusion depends on that.

## What is run

- **Methods:** `ocr_rules`, `donut`, `small_base`, `small_adapter:4b37a24a7b4a` (chosen on validation) and the strong model
  Qwen3-VL-8B. Each reads every photo once.
- The small models, Donut and OCR run on the laptop, as for calibration. The strong model runs on a Colab L4.
- **Policies:** all of those in `docs/routing.md`, with the saved thresholds (0 for `small_base`, `small_adapter` and
  `cascade`).
- **Main comparisons**, all in valid claims paid in full: `cascade` with `small_adapter`, `cascade` with
  `small_adapter_no_threshold`, and `small_adapter` with `small_base`.
- **The question for safety:** how many automatic payments are wrong, by kind of claim.

## Rules

- A photo is read again only after a technical failure (`error` or `timeout`). An invalid answer stays as it is.
- Nothing is scored until all five methods have read every photo. Then the tables are made once.
- No prompt, threshold, rule, adapter or label changes after that. An error found in the scoring code would be fixed,
  and described here with the results before and after.
- Intervals are 95% and resample receipts. If no payment is wrong, the exact interval is given, because resampling can't
  show how uncertain zero is.

## Running it

```
claimgate data claims --part test --purpose "..."
claimgate extract --method small_adapter --adapter runs/training/r8_lr2e-4/adapter --part test --purpose "..."
claimgate score --part test --purpose "..."
claimgate replay --part test --purpose "..."
```

The tables are written to `results/test/`.

## What happened in the runs

- 2027-01-01, laptop: all four methods read all 121 photos. No photo ended in a technical failure. `ocr_rules` found nothing
  on one receipt, which counts as its answer.
- The first attempts with `ocr_rules` and `donut` read nothing, because Tesseract and Donut's files were no longer on the
  laptop. Both were installed again in the same versions. Before reading the test photos, `ocr_rules` gave its stored
  answers on all 81 clean validation receipts, and `donut` on the 5 that were tried.
- Same day, Colab L4: the strong model read the same 121 photos, 11.9 seconds each on average, all answers valid. The new
  photos made there have the same bytes as the laptop's. Its line in the access log was copied
  from Colab.
- The tables were made once, after all five methods were complete. No scoring code was changed afterwards. The payments,
  wrong payments and completed claims of `small_adapter_no_threshold`, `strong_only` and `cascade` were counted again
  separately, with the same routing and engine, and agree.

## Results

All tables are in `results/test/extraction.md` and `results/test/policies.md`. People, claims and payments are made up; the
receipts are real. Half the claims are invalid, far more than in practice, so the tables also show lower shares.

### Reading

Original labels, all 100 receipts:

| Method | Micro F1 (95% interval) | Exact total | Exact items |
|---|---|---|---|
| `donut` | 0.867 (0.829 to 0.902) | 98% | 64% |
| **`small_adapter`** | 0.863 (0.829 to 0.894) | 97% | 57% |
| `strong` | 0.815 (0.779 to 0.850) | 93% | 55% |
| `small_base` | 0.600 (0.558 to 0.640) | 87% | 43% |
| `ocr_rules` | 0.282 (0.223 to 0.343) | 40% | 2% |

- **Training added 0.263 to the small model's F1** (0.226 to 0.302). In all four tables the gain is 0.26 to 0.27.
- **The trained 2B model is level with Donut,** which was made for this dataset. The difference changes sign between the
  tables and always includes zero.
- It scores 0.047 above the untrained 8B model (0.015 to 0.080). In one of the four tables that interval includes zero.
- On validation, also read on the laptop, the trained model had 0.883. That score helped choose it, so a lower one here was expected.

### Payments

Original labels, all receipts, 184 claims of which 92 are valid:

| Policy | Valid claims paid | Wrong / automatic payments | Exact 95% interval | USD per 1,000 claims |
|---|---|---|---|---|
| `small_base` | 35.9% | 0 / 33 | 0% to 10.6% | 0.570 |
| `small_adapter` (in the service) | 62.0% | 0 / 57 | 0% to 6.3% | 0.460 |
| `small_adapter_no_threshold` | 65.2% | 0 / 60 | 0% to 6.0% | 0.460 |
| `strong_only` | 63.0% | 0 / 58 | 0% to 6.2% | 0.891 |
| **`cascade`** | **68.5%** | 0 / 63 | 0% to 5.7% | 0.647 |
| `perfect_router` (upper bound) | 78.3% | 0 / 72 | 0% to 5.0% | 0.235 |

The same in all four tables:

| | Original, 100 | Original, 71 | Corrected, 100 | Corrected, 71 |
|---|---|---|---|---|
| `small_adapter`, valid claims paid | 62.0% | 55.6% | 57.6% | 52.9% |
| `cascade`, valid claims paid | 68.5% | 61.9% | 66.7% | 62.9% |
| `cascade` wrong / automatic payments | 0 / 63 | 0 / 39 | **1 / 67** | 0 / 44 |
| `cascade` minus `small_adapter` | +6.5 (+2.2 to +12.0) | +6.3 (+1.6 to +12.7) | +9.1 (+4.0 to +15.2) | +10.0 (+4.3 to +17.1) |
| `cascade` minus `small_adapter_no_threshold` | +3.3 (-3.3 to +9.8) | +1.6 (-6.3 to +9.5) | +4.0 (-2.0 to +10.1) | +4.3 (-4.3 to +12.9) |
| `small_adapter` minus `small_base` | +26.1 (+16.3 to +37.0) | +28.6 (+17.5 to +41.3) | +24.2 (+15.2 to +34.3) | +25.7 (+14.3 to +37.1) |

- **The cascade pays more valid claims than the calibrated small model,** in all four tables. It costs 41% more in the main
  table and 44% to 57% more in the others.
- **In these tables the small model alone made no wrong payment,** with or without its checks. The cascade's only one here
  came from asking the strong model. The count by printed amounts below adds to both.
- **It is not clearly better than the small model without its checks.** All four of those intervals include zero. On these
  claims that policy made no wrong payment either, so the test doesn't show that the checks are needed for safety.
- **No wrong payment doesn't mean none will happen.** With 63 payments, a rate of up to 5.7% is still possible.
- **No valid claim was rejected.** Those not paid go to a person. For the cascade that is 29 of 92: in 19 of them the only
  reason is an item name that nearly matches, which is one of the cases the agent is for. The agent is not part of this
  test.
- Without copies, fewer valid claims are paid. Part of the result on all 100 may come from receipts like those in training.

### The one wrong payment in these tables

`CLM-2893ca3bf57c`, on `cord-test-0033`, with the corrected labels: a duplicate with a new photo, paid by `strong_only` and
`cascade`. Its own label was not corrected. In the corrected set this receipt got a duplicate,
and in the original set a claim over the limit. It has a copy elsewhere, so it is not among the 71.

1. The small model misread the total, as 19,557. Its amounts didn't add up, so the cascade asked the strong model. Used
   alone, the small model would not have paid, because the claim was above the total it read.
2. The strong model read all three items correctly, but 149,107 instead of 148,127.
3. The cascade accepted that, because its arithmetic check allows 1%. The other amounts that the strong model read add up
   to exactly 148,127, so a stricter check would have caught it.
4. The duplicate rules need an equal total or a photo within 8 bits. The total was misread and the photo is 10 bits away.
   So identical items from the same employee raised no flag, and Rp 148,127 was paid a second time.

**So a misread total can hide a re-photographed duplicate.** Nothing was changed after this result. A later version could
send a claim to a person when its items match an earlier claim, even if the totals differ. That would need new test data.

### Wrong payments by printed amounts

Found on 2027-01-01, after the results above were published, while reading photos for [failures.md](failures.md).

**The amount parser reads "165000.00" as 16,500,000.** It removes the cents only if the number has another separator.
Claims, correct answers and readings all use it, so the tables above can't show the error.

`pilots/recount_printed.py` counts again. It changes no claim, reading or decision. On the receipts whose labelled total is
printed this way (`cord-test-0041` and `cord-test-0043`) it divides the allowed amount by 100.

| Wrong / automatic payments | Original, 100 | Original, 71 | Corrected, 100 | Corrected, 71 |
|---|---|---|---|---|
| `small_base` | 1 / 33 | 0 / 17 | 1 / 33 | 0 / 19 |
| `small_adapter` | 1 / 57 (0.0% to 9.4%) | 0 / 35 | 1 / 57 | 0 / 37 |
| `small_adapter_no_threshold` | 1 / 60 | 0 / 38 | 1 / 62 | 0 / 41 |
| `strong_only` | 1 / 58 | 0 / 36 | 3 / 61 | 1 / 41 |
| `cascade` | 1 / 63 (0.0% to 8.5%) | 0 / 39 | 3 / 67 (0.9% to 12.5%) | 1 / 44 |

- **In the main table it is the same payment for every policy:** `CLM-ad755a0ca26f`, a valid claim on `cord-test-0043`.
  Rp 16,500,000 was paid on a receipt for Rp 165,000.
- So each policy pays one valid claim fewer correctly: 60.9% instead of 62.0% for `small_adapter`, 67.4% instead of 68.5%
  for `cascade`. The differences between the policies in the main table stay the same.
- **The claim has the same mistake,** in its amount and its item price, because the generator made it from the label. With the
  true item price the claim goes to a person, whatever the amount. With the item price 100 times too high, any amount up to
  16,500,000 is paid if the policy allows it. This was tried with the stored reading of the small model.
- **The effect on calibration is not known.** That data is only for setting the threshold, so it was not counted. The 7.5%
  limit therefore holds only for amounts as the parser reads them.
- **The parser was not changed in version 1,** which this page describes. Version 2 fixes it ([report.md](report.md)). These receipts
  can't prove the fix, because the error was found on them.

All counts and claims: `results/test/printed_amounts.md`. This page belongs to the git tag `v1`. The commands above now write version
2's tables, to `results/test/v2/`.
