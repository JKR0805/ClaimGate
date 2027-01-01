# Routing

> **Correction, 2027-01-01.** The wrong payments on this page are counted with amounts as the parser reads them. It reads
> "70000.00" as 7,000,000. By the printed amounts, on validation the trained adapter and the cascade each made 2 wrong
> payments (of 54 and 59), the adapter without checks 2 of 59, the strong model 1 of 55 and the untrained model none.
> Calibration was not counted again. Version 2 fixes this, and its calibration gave the same counts as below: 1 wrong of 71
> for the adapter and 1 of 77 for the cascade at 7.5%, and 0 of 53 for the untrained model at 5%. See [final_test.md](final_test.md#wrong-payments-by-printed-amounts).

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
- **Costs use L4 seconds.** The small model's times from the laptop are never used. Without an L4 time, its cost
  shows as "not measured". The times are in `results/l4_seconds.json`: the mean of 30 validation receipts on
  2026-12-29, without the first, which includes warm-up.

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

## Calibration, 2026-12-29

The order of thresholds was committed (`80508aa`) before any calibration claim was scored. Each policy was calibrated
once, on 192 claims from 192 receipts. "Wrong" means more was paid than allowed.

| Policy | Limits tried | Limit met | Threshold | Wrong / automatic payments |
|---|---|---|---|---|
| `small_base` | 5% | 5% | 0 | 0 / 50 |
| `small_adapter` | 5%, 7.5% | 7.5% | 0 | 1 / 71 |
| `cascade` | 5%, 7.5% | 7.5% | 0 | 1 / 77 |

- **The trained adapter and the cascade missed the planned 5% limit.** With 1 wrong payment, at least 77 payments are
  needed to pass at 5%. The adapter's first threshold had 71, and the cascade's had 66, so testing stopped there. The
  cascade's threshold 0 had 77, but it was second in the order and could no longer be tested at 5%.
- **The chosen threshold is 0 for all three**, so the confidence score decides nothing. What remains is the valid
  output and the two checks, arithmetic and count.
- **`small_base` passing 5% doesn't make it safer.** It made fewer payments and none of them was wrong. The difference
  is one payment.
- The wrong payment has not been looked at, because calibration data is only for choosing the threshold.

## Policies on validation

158 claims from 79 clean receipts, 79 of them valid. No policy made a wrong payment, by the parser's amounts (see the top of this page).

| Policy | Valid claims paid | Automation | USD per 1,000 claims |
|---|---|---|---|
| `small_base` | 32 | 23.4% | 0.570 |
| `small_adapter` | 54 | 39.2% | 0.460 |
| `small_adapter_no_threshold` | 59 | 43.0% | 0.460 |
| `strong_only` | 55 | 40.5% | 0.915 |
| `cascade` | 59 | 42.4% | 0.657 |
| `perfect_router` | 65 | 46.8% | 0.229 |

- **The cascade pays 5 more valid claims than the calibrated adapter**, 6.3 points (95% interval 1.3 to 12.7), and
  costs 43% more.
- **It pays no more than the adapter alone without checks** (0 points, -5.1 to +5.1). It recovers the claims that its
  own checks hold back.
- **It doesn't beat random mixing here.** Sending a random 40% of claims to the strong model pays 60 valid claims for
  0.591.
- 15 of the 27 escalated claims were accepted after the strong model, 13 by arithmetic and 2 by agreement.
- 0 wrong payments out of 59 is still compatible with a rate of about 5%. These receipts also set the order of
  thresholds and chose the adapter, so the test part has to confirm all of this.
