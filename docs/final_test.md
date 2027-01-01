# The final test

**Everything except "Results" was written and committed before any model in this project read a test receipt.** The test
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
