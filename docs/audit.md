# Label audit

Written by `claimgate data audit`. Test labels are not read.

| | training (800) | validation (100) |
|---|---|---|
| Receipts | 800 | 100 |
| Readable total | 779 | 98 |
| Can carry a claim | 765 | 97 |
| One item only | 346 | 46 |
| Median total (Rp) | 45,901 | 42,250 |
| 75th percentile total (Rp) | 101,320 | 86,950 |
| Largest total (Rp) | 39,900,000 | 7,000,000 |
| Total and all item prices readable | 769 | 97 |
| Of those, adding up within 1% | 711 | 91 |
| Same total and items as another receipt in the part | 170 | 4 |
| Near-duplicate photo in the part | 102 | 4 |

## Receipts showing each amount

| Field | training (800) | validation (100) |
|---|---|---|
| subtotal | 530 | 67 |
| tax | 352 | 47 |
| service | 98 | 13 |
| discount | 61 | 6 |
| total | 779 | 98 |
| cash | 517 | 64 |
| change | 500 | 64 |

## Receipts whose labels don't add up

A failed check doesn't mean the label is wrong. It sends a receipt to the strong model.

- training (800): cord-train-0020, cord-train-0033, cord-train-0063, cord-train-0068, cord-train-0149, cord-train-0153, cord-train-0156, cord-train-0162, cord-train-0167, cord-train-0171, cord-train-0173, cord-train-0175, cord-train-0181, cord-train-0182, cord-train-0219, cord-train-0231, cord-train-0235, cord-train-0271, cord-train-0279, cord-train-0290, cord-train-0297, cord-train-0304, cord-train-0324, cord-train-0328, cord-train-0332, cord-train-0343, cord-train-0355, cord-train-0361, cord-train-0369, cord-train-0380, cord-train-0404, cord-train-0407, cord-train-0421, cord-train-0436, cord-train-0448, cord-train-0476, cord-train-0502, cord-train-0505, cord-train-0543, cord-train-0563, cord-train-0567, cord-train-0592, cord-train-0607, cord-train-0614, cord-train-0640, cord-train-0664, cord-train-0693, cord-train-0710, cord-train-0719, cord-train-0730, cord-train-0744, cord-train-0748, cord-train-0778, cord-train-0785, cord-train-0787, cord-train-0791, cord-train-0797, cord-train-0798
- validation (100): cord-validation-0008, cord-validation-0055, cord-validation-0071, cord-validation-0084, cord-validation-0091, cord-validation-0094
