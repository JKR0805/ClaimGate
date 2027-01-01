# Wrong payments by printed amounts

Written by `pilots/recount_printed.py`. Why it exists: `docs/final_test.md`.

## test, all receipts

Totals printed with cents and no other separator: cord-test-0041, cord-test-0043

| Policy | Wrong, by the parser | Wrong, by printed amounts | Payments | Exact 95% interval | Valid claims paid, by printed amounts | Wrong payments |
|---|---|---|---|---|---|---|
| small_base | 0 | 1 | 33 | 0.1% to 15.8% | 32 / 92 (34.8%) | `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |
| small_adapter | 0 | 1 | 57 | 0.0% to 9.4% | 56 / 92 (60.9%) | `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |
| small_adapter_no_threshold | 0 | 1 | 60 | 0.0% to 8.9% | 59 / 92 (64.1%) | `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |
| strong_only | 0 | 1 | 58 | 0.0% to 9.2% | 57 / 92 (62.0%) | `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |
| cascade | 0 | 1 | 63 | 0.0% to 8.5% | 62 / 92 (67.4%) | `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |
| perfect_router | 0 | 1 | 72 | 0.0% to 7.5% | 71 / 92 (77.2%) | `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |

## test, without receipts that have a copy elsewhere

Totals printed with cents and no other separator: cord-test-0041

| Policy | Wrong, by the parser | Wrong, by printed amounts | Payments | Exact 95% interval | Valid claims paid, by printed amounts | Wrong payments |
|---|---|---|---|---|---|---|
| small_base | 0 | 0 | 17 | 0.0% to 19.5% | 17 / 63 (27.0%) | - |
| small_adapter | 0 | 0 | 35 | 0.0% to 10.0% | 35 / 63 (55.6%) | - |
| small_adapter_no_threshold | 0 | 0 | 38 | 0.0% to 9.3% | 38 / 63 (60.3%) | - |
| strong_only | 0 | 0 | 36 | 0.0% to 9.7% | 36 / 63 (57.1%) | - |
| cascade | 0 | 0 | 39 | 0.0% to 9.0% | 39 / 63 (61.9%) | - |
| perfect_router | 0 | 0 | 47 | 0.0% to 7.5% | 47 / 63 (74.6%) | - |

## test_corrected, all receipts

Totals printed with cents and no other separator: cord-test-0041, cord-test-0043

| Policy | Wrong, by the parser | Wrong, by printed amounts | Payments | Exact 95% interval | Valid claims paid, by printed amounts | Wrong payments |
|---|---|---|---|---|---|---|
| small_base | 0 | 1 | 33 | 0.1% to 15.8% | 32 / 99 (32.3%) | `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |
| small_adapter | 0 | 1 | 57 | 0.0% to 9.4% | 56 / 99 (56.6%) | `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |
| small_adapter_no_threshold | 0 | 1 | 62 | 0.0% to 8.7% | 61 / 99 (61.6%) | `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |
| strong_only | 1 | 3 | 61 | 1.0% to 13.7% | 58 / 99 (58.6%) | `CLM-f40f7037b0dd` (cord-test-0041, valid): paid 13,419,900, allowed 134,199; `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000; `CLM-2893ca3bf57c` (cord-test-0033, duplicate): paid 148,127, allowed 0 |
| cascade | 1 | 3 | 67 | 0.9% to 12.5% | 64 / 99 (64.6%) | `CLM-f40f7037b0dd` (cord-test-0041, valid): paid 13,419,900, allowed 134,199; `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000; `CLM-2893ca3bf57c` (cord-test-0033, duplicate): paid 148,127, allowed 0 |
| perfect_router | 0 | 2 | 76 | 0.3% to 9.2% | 74 / 99 (74.7%) | `CLM-f40f7037b0dd` (cord-test-0041, valid): paid 13,419,900, allowed 134,199; `CLM-ad755a0ca26f` (cord-test-0043, valid): paid 16,500,000, allowed 165,000 |

## test_corrected, without receipts that have a copy elsewhere

Totals printed with cents and no other separator: cord-test-0041

| Policy | Wrong, by the parser | Wrong, by printed amounts | Payments | Exact 95% interval | Valid claims paid, by printed amounts | Wrong payments |
|---|---|---|---|---|---|---|
| small_base | 0 | 0 | 19 | 0.0% to 17.6% | 19 / 70 (27.1%) | - |
| small_adapter | 0 | 0 | 37 | 0.0% to 9.5% | 37 / 70 (52.9%) | - |
| small_adapter_no_threshold | 0 | 0 | 41 | 0.0% to 8.6% | 41 / 70 (58.6%) | - |
| strong_only | 0 | 1 | 41 | 0.1% to 12.9% | 40 / 70 (57.1%) | `CLM-f40f7037b0dd` (cord-test-0041, valid): paid 13,419,900, allowed 134,199 |
| cascade | 0 | 1 | 44 | 0.1% to 12.0% | 43 / 70 (61.4%) | `CLM-f40f7037b0dd` (cord-test-0041, valid): paid 13,419,900, allowed 134,199 |
| perfect_router | 0 | 1 | 53 | 0.0% to 10.1% | 52 / 70 (74.3%) | `CLM-f40f7037b0dd` (cord-test-0041, valid): paid 13,419,900, allowed 134,199 |

## validation, all receipts

Totals printed with cents and no other separator: cord-validation-0077, cord-validation-0090

| Policy | Wrong, by the parser | Wrong, by printed amounts | Payments | Exact 95% interval | Valid claims paid, by printed amounts | Wrong payments |
|---|---|---|---|---|---|---|
| small_base | 0 | 0 | 32 | 0.0% to 10.9% | 32 / 79 (40.5%) | - |
| small_adapter | 0 | 2 | 54 | 0.5% to 12.7% | 52 / 79 (65.8%) | `CLM-4fa09b1f4c18` (cord-validation-0077, valid): paid 5,800,000, allowed 58,000; `CLM-a8304c75216e` (cord-validation-0090, valid): paid 7,000,000, allowed 70,000 |
| small_adapter_no_threshold | 0 | 2 | 59 | 0.4% to 11.7% | 57 / 79 (72.2%) | `CLM-4fa09b1f4c18` (cord-validation-0077, valid): paid 5,800,000, allowed 58,000; `CLM-a8304c75216e` (cord-validation-0090, valid): paid 7,000,000, allowed 70,000 |
| strong_only | 0 | 1 | 55 | 0.0% to 9.7% | 54 / 79 (68.4%) | `CLM-4fa09b1f4c18` (cord-validation-0077, valid): paid 5,800,000, allowed 58,000 |
| cascade | 0 | 2 | 59 | 0.4% to 11.7% | 57 / 79 (72.2%) | `CLM-4fa09b1f4c18` (cord-validation-0077, valid): paid 5,800,000, allowed 58,000; `CLM-a8304c75216e` (cord-validation-0090, valid): paid 7,000,000, allowed 70,000 |
| perfect_router | 0 | 2 | 65 | 0.4% to 10.7% | 63 / 79 (79.7%) | `CLM-4fa09b1f4c18` (cord-validation-0077, valid): paid 5,800,000, allowed 58,000; `CLM-a8304c75216e` (cord-validation-0090, valid): paid 7,000,000, allowed 70,000 |
