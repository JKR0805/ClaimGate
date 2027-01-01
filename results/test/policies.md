# test, all receipts

184 claims from 92 receipts

| Policy | Automation | Wrong / automatic payments | Wrong-payment rate (95% interval) | Overpaid share | Valid claims completed | Valid claims rejected | USD per 1,000 claims |
|---|---|---|---|---|---|---|---|
| all_review | 0.0% | 0 / 0 | - | - | 0.0% | 0.0% | 0.000 |
| ocr_rules | 6.5% | 0 / 2 | 0.0% (exact: 0.0% to 84.2%) | 0.0% | 2.2% | 0.0% | 0.000 |
| small_base | 21.7% | 0 / 33 | 0.0% (exact: 0.0% to 10.6%) | 0.0% | 35.9% | 0.0% | 0.570 |
| small_adapter | 34.8% | 0 / 57 | 0.0% (exact: 0.0% to 6.3%) | 0.0% | 62.0% | 0.0% | 0.460 |
| small_adapter_no_threshold | 38.0% | 0 / 60 | 0.0% (exact: 0.0% to 6.0%) | 0.0% | 65.2% | 0.0% | 0.460 |
| strong_only | 37.0% | 0 / 58 | 0.0% (exact: 0.0% to 6.2%) | 0.0% | 63.0% | 0.0% | 0.891 |
| random_mix_0.0 | 38.0% | 0 / 60 | 0.0% (exact: 0.0% to 6.0%) | 0.0% | 65.2% | 0.0% | 0.460 |
| random_mix_0.1 | 37.5% | 0 / 59 | 0.0% (exact: 0.0% to 6.1%) | 0.0% | 64.1% | 0.0% | 0.485 |
| random_mix_0.2 | 36.4% | 0 / 57 | 0.0% (exact: 0.0% to 6.3%) | 0.0% | 62.0% | 0.0% | 0.513 |
| random_mix_0.3 | 37.0% | 0 / 58 | 0.0% (exact: 0.0% to 6.2%) | 0.0% | 63.0% | 0.0% | 0.565 |
| random_mix_0.4 | 37.5% | 0 / 59 | 0.0% (exact: 0.0% to 6.1%) | 0.0% | 64.1% | 0.0% | 0.603 |
| random_mix_0.5 | 36.4% | 0 / 57 | 0.0% (exact: 0.0% to 6.3%) | 0.0% | 62.0% | 0.0% | 0.632 |
| random_mix_0.6 | 35.3% | 0 / 55 | 0.0% (exact: 0.0% to 6.5%) | 0.0% | 59.8% | 0.0% | 0.676 |
| random_mix_0.7 | 36.4% | 0 / 57 | 0.0% (exact: 0.0% to 6.3%) | 0.0% | 62.0% | 0.0% | 0.740 |
| random_mix_0.8 | 34.8% | 0 / 54 | 0.0% (exact: 0.0% to 6.6%) | 0.0% | 58.7% | 0.0% | 0.779 |
| random_mix_0.9 | 36.4% | 0 / 57 | 0.0% (exact: 0.0% to 6.3%) | 0.0% | 62.0% | 0.0% | 0.839 |
| random_mix_1.0 | 37.0% | 0 / 58 | 0.0% (exact: 0.0% to 6.2%) | 0.0% | 63.0% | 0.0% | 0.891 |
| cascade | 39.1% | 0 / 63 | 0.0% (exact: 0.0% to 5.7%) | 0.0% | 68.5% | 0.0% | 0.647 |
| perfect_router | 44.6% | 0 / 72 | 0.0% (exact: 0.0% to 5.0%) | 0.0% | 78.3% | 0.0% | 0.235 |

Cascade payments accepted because both models agreed: 0, of which wrong: 0.

## Wrong payments by kind of claim

| Policy | amount_inflated (of 21) | duplicate (of 20) | excluded_item (of 15) | item_added (of 20) | over_cap (of 16) | valid (of 92) |
|---|---|---|---|---|---|---|
| all_review | 0 | 0 | 0 | 0 | 0 | 0 |
| ocr_rules | 0 | 0 | 0 | 0 | 0 | 0 |
| small_base | 0 | 0 | 0 | 0 | 0 | 0 |
| small_adapter | 0 | 0 | 0 | 0 | 0 | 0 |
| small_adapter_no_threshold | 0 | 0 | 0 | 0 | 0 | 0 |
| strong_only | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.0 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.1 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.2 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.3 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.4 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.5 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.6 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.7 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.8 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.9 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_1.0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cascade | 0 | 0 | 0 | 0 | 0 | 0 |
| perfect_router | 0 | 0 | 0 | 0 | 0 | 0 |

## Difference in valid claims completed

| Policies | Difference (95% interval) |
|---|---|
| cascade minus small_adapter | +6.5% (+2.2% to +12.0%) |
| cascade minus small_adapter_no_threshold | +3.3% (-3.3% to +9.8%) |
| small_adapter minus small_base | +26.1% (+16.3% to +37.0%) |

## If invalid claims were rarer

Automation, then the wrong-payment rate, for assumed shares of invalid claims.

| Policy | 1% | 5% | 10% | 50% |
|---|---|---|---|---|
| all_review | 0.0%, - | 0.0%, - | 0.0%, - | 0.0%, - |
| ocr_rules | 2.3%, 0.0% | 2.6%, 0.0% | 3.0%, 0.0% | 6.5%, 0.0% |
| small_base | 35.6%, 0.0% | 34.5%, 0.0% | 33.0%, 0.0% | 21.7%, 0.0% |
| small_adapter | 61.4%, 0.0% | 59.2%, 0.0% | 56.5%, 0.0% | 34.8%, 0.0% |
| small_adapter_no_threshold | 64.7%, 0.0% | 62.5%, 0.0% | 59.8%, 0.0% | 38.0%, 0.0% |
| strong_only | 62.5%, 0.0% | 60.4%, 0.0% | 57.8%, 0.0% | 37.0%, 0.0% |
| random_mix_0.0 | 64.7%, 0.0% | 62.5%, 0.0% | 59.8%, 0.0% | 38.0%, 0.0% |
| random_mix_0.1 | 63.6%, 0.0% | 61.5%, 0.0% | 58.8%, 0.0% | 37.5%, 0.0% |
| random_mix_0.2 | 61.4%, 0.0% | 59.4%, 0.0% | 56.8%, 0.0% | 36.4%, 0.0% |
| random_mix_0.3 | 62.5%, 0.0% | 60.4%, 0.0% | 57.8%, 0.0% | 37.0%, 0.0% |
| random_mix_0.4 | 63.6%, 0.0% | 61.5%, 0.0% | 58.8%, 0.0% | 37.5%, 0.0% |
| random_mix_0.5 | 61.4%, 0.0% | 59.4%, 0.0% | 56.8%, 0.0% | 36.4%, 0.0% |
| random_mix_0.6 | 59.3%, 0.0% | 57.3%, 0.0% | 54.9%, 0.0% | 35.3%, 0.0% |
| random_mix_0.7 | 61.4%, 0.0% | 59.4%, 0.0% | 56.8%, 0.0% | 36.4%, 0.0% |
| random_mix_0.8 | 58.2%, 0.0% | 56.3%, 0.0% | 53.9%, 0.0% | 34.8%, 0.0% |
| random_mix_0.9 | 61.4%, 0.0% | 59.4%, 0.0% | 56.8%, 0.0% | 36.4%, 0.0% |
| random_mix_1.0 | 62.5%, 0.0% | 60.4%, 0.0% | 57.8%, 0.0% | 37.0%, 0.0% |
| cascade | 67.9%, 0.0% | 65.5%, 0.0% | 62.6%, 0.0% | 39.1%, 0.0% |
| perfect_router | 77.6%, 0.0% | 74.9%, 0.0% | 71.5%, 0.0% | 44.6%, 0.0% |

# test, without receipts that have a copy elsewhere

126 claims from 63 receipts

| Policy | Automation | Wrong / automatic payments | Wrong-payment rate (95% interval) | Overpaid share | Valid claims completed | Valid claims rejected | USD per 1,000 claims |
|---|---|---|---|---|---|---|---|
| all_review | 0.0% | 0 / 0 | - | - | 0.0% | 0.0% | 0.000 |
| ocr_rules | 7.1% | 0 / 1 | 0.0% (exact: 0.0% to 97.5%) | 0.0% | 1.6% | 0.0% | 0.000 |
| small_base | 17.5% | 0 / 17 | 0.0% (exact: 0.0% to 19.5%) | 0.0% | 27.0% | 0.0% | 0.570 |
| small_adapter | 31.7% | 0 / 35 | 0.0% (exact: 0.0% to 10.0%) | 0.0% | 55.6% | 0.0% | 0.460 |
| small_adapter_no_threshold | 36.5% | 0 / 38 | 0.0% (exact: 0.0% to 9.3%) | 0.0% | 60.3% | 0.0% | 0.460 |
| strong_only | 34.9% | 0 / 36 | 0.0% (exact: 0.0% to 9.7%) | 0.0% | 57.1% | 0.0% | 0.906 |
| random_mix_0.0 | 36.5% | 0 / 38 | 0.0% (exact: 0.0% to 9.3%) | 0.0% | 60.3% | 0.0% | 0.460 |
| random_mix_0.1 | 36.5% | 0 / 38 | 0.0% (exact: 0.0% to 9.3%) | 0.0% | 60.3% | 0.0% | 0.480 |
| random_mix_0.2 | 37.3% | 0 / 39 | 0.0% (exact: 0.0% to 9.0%) | 0.0% | 61.9% | 0.0% | 0.518 |
| random_mix_0.3 | 37.3% | 0 / 39 | 0.0% (exact: 0.0% to 9.0%) | 0.0% | 61.9% | 0.0% | 0.564 |
| random_mix_0.4 | 37.3% | 0 / 39 | 0.0% (exact: 0.0% to 9.0%) | 0.0% | 61.9% | 0.0% | 0.602 |
| random_mix_0.5 | 36.5% | 0 / 38 | 0.0% (exact: 0.0% to 9.3%) | 0.0% | 60.3% | 0.0% | 0.638 |
| random_mix_0.6 | 37.3% | 0 / 39 | 0.0% (exact: 0.0% to 9.0%) | 0.0% | 61.9% | 0.0% | 0.687 |
| random_mix_0.7 | 36.5% | 0 / 38 | 0.0% (exact: 0.0% to 9.3%) | 0.0% | 60.3% | 0.0% | 0.729 |
| random_mix_0.8 | 35.7% | 0 / 37 | 0.0% (exact: 0.0% to 9.5%) | 0.0% | 58.7% | 0.0% | 0.779 |
| random_mix_0.9 | 36.5% | 0 / 38 | 0.0% (exact: 0.0% to 9.3%) | 0.0% | 60.3% | 0.0% | 0.841 |
| random_mix_1.0 | 34.9% | 0 / 36 | 0.0% (exact: 0.0% to 9.7%) | 0.0% | 57.1% | 0.0% | 0.906 |
| cascade | 36.5% | 0 / 39 | 0.0% (exact: 0.0% to 9.0%) | 0.0% | 61.9% | 0.0% | 0.705 |
| perfect_router | 43.7% | 0 / 47 | 0.0% (exact: 0.0% to 7.5%) | 0.0% | 74.6% | 0.0% | 0.234 |

Cascade payments accepted because both models agreed: 0, of which wrong: 0.

## Wrong payments by kind of claim

| Policy | amount_inflated (of 14) | duplicate (of 13) | excluded_item (of 13) | item_added (of 15) | over_cap (of 8) | valid (of 63) |
|---|---|---|---|---|---|---|
| all_review | 0 | 0 | 0 | 0 | 0 | 0 |
| ocr_rules | 0 | 0 | 0 | 0 | 0 | 0 |
| small_base | 0 | 0 | 0 | 0 | 0 | 0 |
| small_adapter | 0 | 0 | 0 | 0 | 0 | 0 |
| small_adapter_no_threshold | 0 | 0 | 0 | 0 | 0 | 0 |
| strong_only | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.0 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.1 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.2 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.3 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.4 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.5 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.6 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.7 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.8 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.9 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_1.0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cascade | 0 | 0 | 0 | 0 | 0 | 0 |
| perfect_router | 0 | 0 | 0 | 0 | 0 | 0 |

## Difference in valid claims completed

| Policies | Difference (95% interval) |
|---|---|
| cascade minus small_adapter | +6.3% (+1.6% to +12.7%) |
| cascade minus small_adapter_no_threshold | +1.6% (-6.3% to +9.5%) |
| small_adapter minus small_base | +28.6% (+17.5% to +41.3%) |

## If invalid claims were rarer

Automation, then the wrong-payment rate, for assumed shares of invalid claims.

| Policy | 1% | 5% | 10% | 50% |
|---|---|---|---|---|
| all_review | 0.0%, - | 0.0%, - | 0.0%, - | 0.0%, - |
| ocr_rules | 1.7%, 0.0% | 2.1%, 0.0% | 2.7%, 0.0% | 7.1%, 0.0% |
| small_base | 26.8%, 0.0% | 26.0%, 0.0% | 25.1%, 0.0% | 17.5%, 0.0% |
| small_adapter | 55.1%, 0.0% | 53.2%, 0.0% | 50.8%, 0.0% | 31.7%, 0.0% |
| small_adapter_no_threshold | 59.8%, 0.0% | 57.9%, 0.0% | 55.6%, 0.0% | 36.5%, 0.0% |
| strong_only | 56.7%, 0.0% | 54.9%, 0.0% | 52.7%, 0.0% | 34.9%, 0.0% |
| random_mix_0.0 | 59.8%, 0.0% | 57.9%, 0.0% | 55.6%, 0.0% | 36.5%, 0.0% |
| random_mix_0.1 | 59.8%, 0.0% | 57.9%, 0.0% | 55.6%, 0.0% | 36.5%, 0.0% |
| random_mix_0.2 | 61.4%, 0.0% | 59.4%, 0.0% | 57.0%, 0.0% | 37.3%, 0.0% |
| random_mix_0.3 | 61.4%, 0.0% | 59.4%, 0.0% | 57.0%, 0.0% | 37.3%, 0.0% |
| random_mix_0.4 | 61.4%, 0.0% | 59.4%, 0.0% | 57.0%, 0.0% | 37.3%, 0.0% |
| random_mix_0.5 | 59.8%, 0.0% | 57.9%, 0.0% | 55.6%, 0.0% | 36.5%, 0.0% |
| random_mix_0.6 | 61.4%, 0.0% | 59.4%, 0.0% | 57.0%, 0.0% | 37.3%, 0.0% |
| random_mix_0.7 | 59.8%, 0.0% | 57.9%, 0.0% | 55.6%, 0.0% | 36.5%, 0.0% |
| random_mix_0.8 | 58.3%, 0.0% | 56.4%, 0.0% | 54.1%, 0.0% | 35.7%, 0.0% |
| random_mix_0.9 | 59.8%, 0.0% | 57.9%, 0.0% | 55.6%, 0.0% | 36.5%, 0.0% |
| random_mix_1.0 | 56.7%, 0.0% | 54.9%, 0.0% | 52.7%, 0.0% | 34.9%, 0.0% |
| cascade | 61.4%, 0.0% | 59.4%, 0.0% | 56.8%, 0.0% | 36.5%, 0.0% |
| perfect_router | 74.0%, 0.0% | 71.5%, 0.0% | 68.4%, 0.0% | 43.7%, 0.0% |

# test_corrected, all receipts

198 claims from 99 receipts

| Policy | Automation | Wrong / automatic payments | Wrong-payment rate (95% interval) | Overpaid share | Valid claims completed | Valid claims rejected | USD per 1,000 claims |
|---|---|---|---|---|---|---|---|
| all_review | 0.0% | 0 / 0 | - | - | 0.0% | 0.0% | 0.000 |
| ocr_rules | 6.6% | 0 / 2 | 0.0% (exact: 0.0% to 84.2%) | 0.0% | 2.0% | 0.0% | 0.000 |
| small_base | 20.2% | 0 / 33 | 0.0% (exact: 0.0% to 10.6%) | 0.0% | 33.3% | 0.0% | 0.570 |
| small_adapter | 33.3% | 0 / 57 | 0.0% (exact: 0.0% to 6.3%) | 0.0% | 57.6% | 0.0% | 0.460 |
| small_adapter_no_threshold | 36.9% | 0 / 62 | 0.0% (exact: 0.0% to 5.8%) | 0.0% | 62.6% | 0.0% | 0.460 |
| strong_only | 36.4% | 1 / 61 | 1.6% (0.0% to 5.2%) | 0.4% | 60.6% | 0.0% | 0.897 |
| random_mix_0.0 | 36.9% | 0 / 62 | 0.0% (exact: 0.0% to 5.8%) | 0.0% | 62.6% | 0.0% | 0.460 |
| random_mix_0.1 | 37.9% | 0 / 64 | 0.0% (exact: 0.0% to 5.6%) | 0.0% | 64.6% | 0.0% | 0.486 |
| random_mix_0.2 | 37.9% | 1 / 64 | 1.6% (0.0% to 5.1%) | 0.4% | 63.6% | 0.0% | 0.540 |
| random_mix_0.3 | 37.4% | 1 / 63 | 1.6% (0.0% to 5.2%) | 0.4% | 62.6% | 0.0% | 0.593 |
| random_mix_0.4 | 37.9% | 1 / 64 | 1.6% (0.0% to 5.1%) | 0.4% | 63.6% | 0.0% | 0.655 |
| random_mix_0.5 | 37.4% | 1 / 63 | 1.6% (0.0% to 5.0%) | 0.4% | 62.6% | 0.0% | 0.687 |
| random_mix_0.6 | 36.9% | 1 / 62 | 1.6% (0.0% to 5.0%) | 0.4% | 61.6% | 0.0% | 0.734 |
| random_mix_0.7 | 37.4% | 1 / 63 | 1.6% (0.0% to 5.0%) | 0.4% | 62.6% | 0.0% | 0.770 |
| random_mix_0.8 | 37.9% | 1 / 64 | 1.6% (0.0% to 4.9%) | 0.4% | 63.6% | 0.0% | 0.807 |
| random_mix_0.9 | 37.4% | 1 / 63 | 1.6% (0.0% to 4.9%) | 0.4% | 62.6% | 0.0% | 0.850 |
| random_mix_1.0 | 36.4% | 1 / 61 | 1.6% (0.0% to 5.2%) | 0.4% | 60.6% | 0.0% | 0.897 |
| cascade | 38.4% | 1 / 67 | 1.5% (0.0% to 4.7%) | 0.4% | 66.7% | 0.0% | 0.661 |
| perfect_router | 43.9% | 0 / 76 | 0.0% (exact: 0.0% to 4.7%) | 0.0% | 76.8% | 0.0% | 0.243 |

Cascade payments accepted because both models agreed: 0, of which wrong: 0.

## Wrong payments by kind of claim

| Policy | amount_inflated (of 22) | duplicate (of 22) | excluded_item (of 14) | item_added (of 22) | over_cap (of 19) | valid (of 99) |
|---|---|---|---|---|---|---|
| all_review | 0 | 0 | 0 | 0 | 0 | 0 |
| ocr_rules | 0 | 0 | 0 | 0 | 0 | 0 |
| small_base | 0 | 0 | 0 | 0 | 0 | 0 |
| small_adapter | 0 | 0 | 0 | 0 | 0 | 0 |
| small_adapter_no_threshold | 0 | 0 | 0 | 0 | 0 | 0 |
| strong_only | 0 | 1 | 0 | 0 | 0 | 0 |
| random_mix_0.0 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.1 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.2 | 0 | 1 | 0 | 0 | 0 | 0 |
| random_mix_0.3 | 0 | 1 | 0 | 0 | 0 | 0 |
| random_mix_0.4 | 0 | 1 | 0 | 0 | 0 | 0 |
| random_mix_0.5 | 0 | 1 | 0 | 0 | 0 | 0 |
| random_mix_0.6 | 0 | 1 | 0 | 0 | 0 | 0 |
| random_mix_0.7 | 0 | 1 | 0 | 0 | 0 | 0 |
| random_mix_0.8 | 0 | 1 | 0 | 0 | 0 | 0 |
| random_mix_0.9 | 0 | 1 | 0 | 0 | 0 | 0 |
| random_mix_1.0 | 0 | 1 | 0 | 0 | 0 | 0 |
| cascade | 0 | 1 | 0 | 0 | 0 | 0 |
| perfect_router | 0 | 0 | 0 | 0 | 0 | 0 |

## Difference in valid claims completed

| Policies | Difference (95% interval) |
|---|---|
| cascade minus small_adapter | +9.1% (+4.0% to +15.2%) |
| cascade minus small_adapter_no_threshold | +4.0% (-2.0% to +10.1%) |
| small_adapter minus small_base | +24.2% (+15.2% to +34.3%) |

## If invalid claims were rarer

Automation, then the wrong-payment rate, for assumed shares of invalid claims.

| Policy | 1% | 5% | 10% | 50% |
|---|---|---|---|---|
| all_review | 0.0%, - | 0.0%, - | 0.0%, - | 0.0%, - |
| ocr_rules | 2.1%, 0.0% | 2.5%, 0.0% | 2.9%, 0.0% | 6.6%, 0.0% |
| small_base | 33.1%, 0.0% | 32.0%, 0.0% | 30.7%, 0.0% | 20.2%, 0.0% |
| small_adapter | 57.1%, 0.0% | 55.2%, 0.0% | 52.7%, 0.0% | 33.3%, 0.0% |
| small_adapter_no_threshold | 62.1%, 0.0% | 60.1%, 0.0% | 57.5%, 0.0% | 36.9%, 0.0% |
| strong_only | 60.1%, 0.0% | 58.2%, 0.1% | 55.8%, 0.2% | 36.4%, 1.6% |
| random_mix_0.0 | 62.1%, 0.0% | 60.1%, 0.0% | 57.5%, 0.0% | 36.9%, 0.0% |
| random_mix_0.1 | 64.1%, 0.0% | 62.0%, 0.0% | 59.3%, 0.0% | 37.9%, 0.0% |
| random_mix_0.2 | 63.1%, 0.0% | 61.1%, 0.1% | 58.5%, 0.2% | 37.9%, 1.6% |
| random_mix_0.3 | 62.1%, 0.0% | 60.1%, 0.1% | 57.6%, 0.2% | 37.4%, 1.6% |
| random_mix_0.4 | 63.1%, 0.0% | 61.1%, 0.1% | 58.5%, 0.2% | 37.9%, 1.6% |
| random_mix_0.5 | 62.1%, 0.0% | 60.1%, 0.1% | 57.6%, 0.2% | 37.4%, 1.6% |
| random_mix_0.6 | 61.1%, 0.0% | 59.1%, 0.1% | 56.7%, 0.2% | 36.9%, 1.6% |
| random_mix_0.7 | 62.1%, 0.0% | 60.1%, 0.1% | 57.6%, 0.2% | 37.4%, 1.6% |
| random_mix_0.8 | 63.1%, 0.0% | 61.1%, 0.1% | 58.5%, 0.2% | 37.9%, 1.6% |
| random_mix_0.9 | 62.1%, 0.0% | 60.1%, 0.1% | 57.6%, 0.2% | 37.4%, 1.6% |
| random_mix_1.0 | 60.1%, 0.0% | 58.2%, 0.1% | 55.8%, 0.2% | 36.4%, 1.6% |
| cascade | 66.1%, 0.0% | 63.8%, 0.1% | 61.0%, 0.2% | 38.4%, 1.5% |
| perfect_router | 76.1%, 0.0% | 73.5%, 0.0% | 70.2%, 0.0% | 43.9%, 0.0% |

# test_corrected, without receipts that have a copy elsewhere

140 claims from 70 receipts

| Policy | Automation | Wrong / automatic payments | Wrong-payment rate (95% interval) | Overpaid share | Valid claims completed | Valid claims rejected | USD per 1,000 claims |
|---|---|---|---|---|---|---|---|
| all_review | 0.0% | 0 / 0 | - | - | 0.0% | 0.0% | 0.000 |
| ocr_rules | 7.1% | 0 / 1 | 0.0% (exact: 0.0% to 97.5%) | 0.0% | 1.4% | 0.0% | 0.000 |
| small_base | 17.1% | 0 / 19 | 0.0% (exact: 0.0% to 17.6%) | 0.0% | 27.1% | 0.0% | 0.570 |
| small_adapter | 31.4% | 0 / 37 | 0.0% (exact: 0.0% to 9.5%) | 0.0% | 52.9% | 0.0% | 0.460 |
| small_adapter_no_threshold | 35.7% | 0 / 41 | 0.0% (exact: 0.0% to 8.6%) | 0.0% | 58.6% | 0.0% | 0.460 |
| strong_only | 35.7% | 0 / 41 | 0.0% (exact: 0.0% to 8.6%) | 0.0% | 58.6% | 0.0% | 0.913 |
| random_mix_0.0 | 35.7% | 0 / 41 | 0.0% (exact: 0.0% to 8.6%) | 0.0% | 58.6% | 0.0% | 0.460 |
| random_mix_0.1 | 37.1% | 0 / 43 | 0.0% (exact: 0.0% to 8.2%) | 0.0% | 61.4% | 0.0% | 0.500 |
| random_mix_0.2 | 37.1% | 0 / 43 | 0.0% (exact: 0.0% to 8.2%) | 0.0% | 61.4% | 0.0% | 0.535 |
| random_mix_0.3 | 35.7% | 0 / 41 | 0.0% (exact: 0.0% to 8.6%) | 0.0% | 58.6% | 0.0% | 0.564 |
| random_mix_0.4 | 35.7% | 0 / 41 | 0.0% (exact: 0.0% to 8.6%) | 0.0% | 58.6% | 0.0% | 0.596 |
| random_mix_0.5 | 35.0% | 0 / 40 | 0.0% (exact: 0.0% to 8.8%) | 0.0% | 57.1% | 0.0% | 0.632 |
| random_mix_0.6 | 33.6% | 0 / 38 | 0.0% (exact: 0.0% to 9.3%) | 0.0% | 54.3% | 0.0% | 0.680 |
| random_mix_0.7 | 35.7% | 0 / 41 | 0.0% (exact: 0.0% to 8.6%) | 0.0% | 58.6% | 0.0% | 0.721 |
| random_mix_0.8 | 35.7% | 0 / 41 | 0.0% (exact: 0.0% to 8.6%) | 0.0% | 58.6% | 0.0% | 0.769 |
| random_mix_0.9 | 35.0% | 0 / 40 | 0.0% (exact: 0.0% to 8.8%) | 0.0% | 57.1% | 0.0% | 0.844 |
| random_mix_1.0 | 35.7% | 0 / 41 | 0.0% (exact: 0.0% to 8.6%) | 0.0% | 58.6% | 0.0% | 0.913 |
| cascade | 36.4% | 0 / 44 | 0.0% (exact: 0.0% to 8.0%) | 0.0% | 62.9% | 0.0% | 0.720 |
| perfect_router | 44.3% | 0 / 53 | 0.0% (exact: 0.0% to 6.7%) | 0.0% | 75.7% | 0.0% | 0.256 |

Cascade payments accepted because both models agreed: 0, of which wrong: 0.

## Wrong payments by kind of claim

| Policy | amount_inflated (of 14) | duplicate (of 16) | excluded_item (of 11) | item_added (of 15) | over_cap (of 14) | valid (of 70) |
|---|---|---|---|---|---|---|
| all_review | 0 | 0 | 0 | 0 | 0 | 0 |
| ocr_rules | 0 | 0 | 0 | 0 | 0 | 0 |
| small_base | 0 | 0 | 0 | 0 | 0 | 0 |
| small_adapter | 0 | 0 | 0 | 0 | 0 | 0 |
| small_adapter_no_threshold | 0 | 0 | 0 | 0 | 0 | 0 |
| strong_only | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.0 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.1 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.2 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.3 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.4 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.5 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.6 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.7 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.8 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_0.9 | 0 | 0 | 0 | 0 | 0 | 0 |
| random_mix_1.0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cascade | 0 | 0 | 0 | 0 | 0 | 0 |
| perfect_router | 0 | 0 | 0 | 0 | 0 | 0 |

## Difference in valid claims completed

| Policies | Difference (95% interval) |
|---|---|
| cascade minus small_adapter | +10.0% (+4.3% to +17.1%) |
| cascade minus small_adapter_no_threshold | +4.3% (-4.3% to +12.9%) |
| small_adapter minus small_base | +25.7% (+14.3% to +37.1%) |

## If invalid claims were rarer

Automation, then the wrong-payment rate, for assumed shares of invalid claims.

| Policy | 1% | 5% | 10% | 50% |
|---|---|---|---|---|
| all_review | 0.0%, - | 0.0%, - | 0.0%, - | 0.0%, - |
| ocr_rules | 1.5%, 0.0% | 2.0%, 0.0% | 2.6%, 0.0% | 7.1%, 0.0% |
| small_base | 26.9%, 0.0% | 26.1%, 0.0% | 25.1%, 0.0% | 17.1%, 0.0% |
| small_adapter | 52.4%, 0.0% | 50.7%, 0.0% | 48.6%, 0.0% | 31.4%, 0.0% |
| small_adapter_no_threshold | 58.1%, 0.0% | 56.3%, 0.0% | 54.0%, 0.0% | 35.7%, 0.0% |
| strong_only | 58.1%, 0.0% | 56.3%, 0.0% | 54.0%, 0.0% | 35.7%, 0.0% |
| random_mix_0.0 | 58.1%, 0.0% | 56.3%, 0.0% | 54.0%, 0.0% | 35.7%, 0.0% |
| random_mix_0.1 | 60.9%, 0.0% | 59.0%, 0.0% | 56.6%, 0.0% | 37.1%, 0.0% |
| random_mix_0.2 | 60.9%, 0.0% | 59.0%, 0.0% | 56.6%, 0.0% | 37.1%, 0.0% |
| random_mix_0.3 | 58.1%, 0.0% | 56.3%, 0.0% | 54.0%, 0.0% | 35.7%, 0.0% |
| random_mix_0.4 | 58.1%, 0.0% | 56.3%, 0.0% | 54.0%, 0.0% | 35.7%, 0.0% |
| random_mix_0.5 | 56.7%, 0.0% | 54.9%, 0.0% | 52.7%, 0.0% | 35.0%, 0.0% |
| random_mix_0.6 | 53.9%, 0.0% | 52.2%, 0.0% | 50.1%, 0.0% | 33.6%, 0.0% |
| random_mix_0.7 | 58.1%, 0.0% | 56.3%, 0.0% | 54.0%, 0.0% | 35.7%, 0.0% |
| random_mix_0.8 | 58.1%, 0.0% | 56.3%, 0.0% | 54.0%, 0.0% | 35.7%, 0.0% |
| random_mix_0.9 | 56.7%, 0.0% | 54.9%, 0.0% | 52.7%, 0.0% | 35.0%, 0.0% |
| random_mix_1.0 | 58.1%, 0.0% | 56.3%, 0.0% | 54.0%, 0.0% | 35.7%, 0.0% |
| cascade | 62.3%, 0.0% | 60.2%, 0.0% | 57.6%, 0.0% | 36.4%, 0.0% |
| perfect_router | 75.1%, 0.0% | 72.6%, 0.0% | 69.4%, 0.0% | 44.3%, 0.0% |
