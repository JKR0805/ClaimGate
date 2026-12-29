# Extraction results

## Validation, before training

The 81 clean validation receipts, before any training in this project. Written by `claimgate score --part validation`.

| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |
|---|---|---|---|---|---|
| donut | 0.904 (0.856 to 0.944) | 100% | 68% | 100% | 0.5 |
| ocr_rules | 0.324 (0.253 to 0.393) | 34% | 2% | 99% | 0.8 |
| small_base | 0.609 (0.556 to 0.659) | 90% | 42% | 100% | 21.2 |

- **Donut sets the bar for the trained adapter.** It was trained on CORD, and maybe on receipts in this project's
  calibration part, so it is a comparison only and can't be used in the cascade. Whether its authors used the
  official validation receipts to choose their weights is unknown, so its score here may be too high.
- **OCR and rules is limited by the reading, not the rules.** Tesseract misses much of the text on creased or blurry
  photos. Five image settings tried on 80 training receipts gave a micro F1 of 0.28 to 0.35. The keywords were
  refined on training receipts only.
- Times are from the laptop. The small model's are not reliable, because the laptop was short of memory. Costs will
  use times from an L4.
- 39 of the small model's 81 outputs are the ones stored in pilot 2, made with the same settings.

## Choosing the training settings

Four runs on an L4, 2026-12-28: 600 training receipts, 3 epochs (114 steps), seed 0, scored on the same 81 clean
validation receipts. The last epoch was the best in all four.

| Setting | Micro F1 (95% interval) | Exact total | Exact items | Valid |
|---|---|---|---|---|
| rank 8, 1e-4 | 0.832 (0.778 to 0.883) | 100% | 60% | 100% |
| **rank 8, 2e-4 (chosen)** | 0.888 (0.844 to 0.930) | 100% | 68% | 100% |
| rank 32, 1e-4 | 0.899 (0.857 to 0.937) | 99% | 67% | 99% |
| rank 32, 2e-4 | 0.899 (0.852 to 0.939) | 96% | 68% | 98% |

F1 differences, with both settings measured on the same resampled receipts:

| Rank 8, 2e-4 minus | Difference (95% interval) |
|---|---|
| rank 8, 1e-4 | +0.056 (+0.028 to +0.087) |
| rank 32, 1e-4 | -0.011 (-0.041 to +0.010) |
| rank 32, 2e-4 | -0.011 (-0.034 to +0.012) |
| Donut | -0.016 (-0.054 to +0.018) |
| untrained small model | +0.279 (+0.223 to +0.339) |

- **Rank 8 with 2e-4 is chosen by the rule set in the plan:** best validation F1, or the smaller rank if within
  noise. Both rank 32 runs score 0.011 higher, and both intervals include zero.
- These intervals cover the choice of receipts, not the training seed. The next section measures that.
- The chosen setting's score is slightly flattering, because the setting and epoch were picked on these receipts.
- The invalid rank 32 outputs (one receipt at 1e-4, two at 2e-4) left out an item's name. They count as misses.

## Seeds and training set size

Four more L4 runs with the chosen setting (rank 8, 2e-4), scored on the same 81 receipts. All ran for 114 steps.

| Run | Receipts | Seed | Micro F1 (95% interval) | F1 at step 114 | Exact total | Exact items |
|---|---|---|---|---|---|---|
| **r8_lr2e-4 (kept)** | 600 | 0 | 0.888 (0.844 to 0.930) | 0.888 | 100% | 68% |
| seed1 | 600 | 1 | 0.896 (0.855 to 0.932) | 0.896 | 100% | 67% |
| seed2 | 600 | 2 | 0.897 (0.856 to 0.933) | 0.897 | 99% | 67% |
| n300 | 300 | 0 | 0.890 (0.848 to 0.927) | 0.880 | 100% | 65% |
| n150 | 150 | 0 | 0.866 (0.815 to 0.913) | 0.866 | 100% | 67% |

All outputs were valid. The micro F1 is from each run's best scoring point: step 76 for n300, and step 114 for the others.

- **Seeds matter little.** The mean over three seeds is 0.893, with a standard deviation of 0.005 and a range of 0.009.
  Three seeds give only a rough idea of the spread.
- **The seed 0 adapter is kept.** The other two score up to 0.009 higher, which is within noise, and picking a seed by
  its validation score would only make that score more flattering.
- **More receipts help less and less.** With seed 0, F1 at step 114 goes from 0.866 to 0.880 to 0.888. Going from 150
  to 600 receipts adds 0.022 (-0.000 to +0.049), so even that gain is not clear of noise. The smaller sets were
  trained with one seed only.
- **Exact items does not improve with more receipts** (65% to 68% in all five runs). 25 of the 81 receipts have an item
  error with all three seeds, so more data of the same kind is unlikely to fix them.

## Merging an adapter

The chosen adapter (rank 8, 2e-4, seed 0) was merged into the model on 2026-12-29 and compared with the unmerged one
on the first 20 clean validation receipts. **19 of 20 outputs are identical.**

The other, `cord-validation-0016`, differs only in one item's count: the unmerged model wrote `"count":"1"` and the
merged one left it out. At that point both models give `count` and `price` the same probability (0.499 each), so
the choice is a tie. Merging rounds the 32-bit adapter into 16-bit weights, and a change that small is enough to tip
it. The field score of the receipt is the same either way (3 right, 1 false positive, 1 missed).
