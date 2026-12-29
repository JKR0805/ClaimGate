# Routing

How a claim is routed is in `BUILD_SPEC.md` section 5.8. This file records the choices the specification leaves open.

## Choices made while building (2026-12-29)

- **A value's range includes its closing quote.** Doubt about whether a name goes on shows in that token. The `first`
  score uses the first token inside the quotes.
- **A value without a known probability scores 0**, so the receipt is escalated.
- **Agreement compares items as a list, not a set.** An item printed twice must be read twice by both models.
- **Missing answers stop calibration and replay.** Otherwise they would look like claims sent to a person.
- **Thresholds tested:** 0 (only the checks) and the nine deciles of the scores on the validation claims used for the
  order. Equal p-values put the stricter threshold first. The order made for the 5% limit is also used for the looser
  ones.
- **The perfect router chooses between the cascade's two models**, so it bounds the cascade, the random mix and each
  model alone. It isn't a bound for `ocr_rules` or `small_base`.
- **Costs use L4 seconds.** The small model's times from the laptop are never used. Until it's timed on an L4, its cost
  shows as "not measured".

## `min` or `first`

Written before any score was seen.

- **Data:** the chosen adapter on the 81 clean validation receipts.
- **Measure:** the area under the ROC curve for telling wrongly read receipts from correct ones. "Wrong" is pilot 2's
  definition: the total differs, or a labelled item has no match.
- **Rule:** `first` is used only if its area is higher and the 95% interval of the paired difference, resampling
  receipts, excludes zero. Otherwise the default, `min`, stays.

**Result, 2026-12-29: `min` stays.** 13 of the 81 receipts are read wrongly.

| | `min` | `first` | `first` minus `min` (95% interval) |
|---|---|---|---|
| Trained adapter, 13 wrong | 0.725 | 0.740 | +0.015 (-0.191 to +0.190) |
| Untrained model, 30 wrong | 0.631 | 0.639 | +0.008 (-0.119 to +0.135) |

- Both scores separate wrong readings from correct ones only moderately. 0.5 would be guessing.
- The arithmetic check fails on 8 of the trained adapter's 13 wrong readings and on 5 of its 68 correct ones.
- **Small-model answers for calibration and results come from the laptop**, where the service will run. 5 of its 81
  answers differ from the L4's, so the two aren't mixed. The L4 is used only to time the small model.

## A claim that tests the wrong thing

Without a threshold, the trained adapter makes 1 wrong payment out of 60 on the validation claims:
`CLM-0c0e220bcd93`, on `cord-validation-0021`. The label lists "Discount BCA 15%" (-Rp 34,363) as an item, and the
generator chose "discount" as the forbidden word. The adapter read the line as a discount, not as an item, so no rule
fired. The reading is reasonable, and a discount is not a purchase a policy would forbid. It's the only negative-price
item in train, calibration and clean validation. The test part has not been looked at.

**The generator was changed, with the user's approval, after this result was seen.** Words of items with a negative
price can no longer be the forbidden ones. One validation claim changed, this one: it now forbids another word on the
same receipt. No calibration claim changed. Results on validation from before the change are not comparable for this
claim.
