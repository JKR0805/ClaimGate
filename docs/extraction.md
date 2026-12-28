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

## Merging an adapter

Checked with pilot 1's adapter on 3 validation receipts: the merged model gave identical outputs. The full check on 20
receipts is done with the adapter chosen after training.
