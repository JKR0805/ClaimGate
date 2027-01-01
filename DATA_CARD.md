# Data card

## CORD v2

| | |
|---|---|
| Source | `naver-clova-ix/cord-v2` on Hugging Face, revision `7f0115a4b758a71d6473b8d085751692da2fef98` |
| Licence | CC BY 4.0 |
| Content | 1,000 photos of Indonesian receipts with labelled items and amounts |
| Not labelled | Merchant, date and location, which were removed before publication. No payment rule uses them |
| In this repository | Receipt IDs, generated claims with item names and prices from the labels, and the models' readings of the validation and test receipts (`results/readings/`). No images |

## How the receipts are used

| Part | Receipts | Use |
|---|---|---|
| Train | 600 | Adapter training |
| Calibration | 200 | Setting the confidence threshold only |
| Validation | 81 of 100 | Choosing models, prompts and rules. 72 for ordering the thresholds |
| Test | 100 | Final results, also shown for the 71 without a copy elsewhere |

`data/splits.json` and `data/validation_clean.json` are written once and never overwritten. Every use of the test
part needs a reason and is logged in `results/test_access.log`.

## Known problems

- **Repeated receipts.** 29 test receipts and 28 validation receipts repeat one from another part, by contents or
  photo.
- **Sums that don't add up.** 58 of the 769 checkable training receipts and 6 of the 97 validation ones. The labels
  may still be right.
- **Amounts with cents and no other separator,** such as "165000.00". This project's parser reads them 100 times too high:
  `cord-test-0041`, `cord-test-0043`, `cord-validation-0077`, `cord-validation-0090` and 5 training receipts. Claims made from
  them have the same error. Calibration was not counted. The largest totals in `docs/audit.md`, 39,900,000 and 7,000,000,
  are this error: the receipts print 399000.00 and 70000.00.
- **Sub-items** (`menu.sub`) are ignored. They appear on 122 of the 800 training receipts.
- **Label errors in the test part.** One person checked the totals and items of all 100 receipts against the photos on
  2026-12-29, before any model had read them. 17 were corrected: 5 have another total and 12 other item names or
  prices, with one receipt in both groups and one where only the notation changed. The labels themselves are untouched.
  The corrections are in `data/test_corrections.json`, and results are reported with both versions. The other fields,
  such as tax and cash, were not checked.

Full figures: [docs/audit.md](docs/audit.md). Two differ from `PLAN.md`: 769 checkable receipts instead of 767, and
711 adding up instead of 704. Seven more add up because 10 labels print the discount with a minus sign, which the
earlier count added back. The two extra checkable receipts come from this project's price parser.

## Generated claims

Employees, accounts, notes, policies and claim histories are invented. Each usable receipt gives one valid claim and
one invalid claim with a single violation. The same seed gives the same claims. The truth is stored in a separate
file from the claims.
