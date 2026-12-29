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
