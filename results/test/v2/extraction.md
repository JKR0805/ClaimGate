# test, all receipts

100 receipts

| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |
|---|---|---|---|---|---|
| donut | 0.868 (0.831 to 0.904) | 98% | 64% | 100% | 0.9 |
| ocr_rules | 0.289 (0.231 to 0.348) | 40% | 2% | 99% | 1.3 |
| small_adapter:4b37a24a7b4a | 0.863 (0.829 to 0.894) | 97% | 57% | 100% | 4.6 |
| small_base | 0.606 (0.565 to 0.645) | 89% | 44% | 100% | 6.1 |
| strong:Qwen/Qwen3-VL-8B-Instruct | 0.815 (0.779 to 0.850) | 93% | 55% | 100% | 10.2 |

F1 of the trained small model minus another method's:

| Minus | Difference (95% interval) |
|---|---|
| donut | -0.006 (-0.037 to +0.026) |
| ocr_rules | +0.574 (+0.504 to +0.640) |
| small_base | +0.256 (+0.220 to +0.294) |
| strong:Qwen/Qwen3-VL-8B-Instruct | +0.047 (+0.015 to +0.080) |

# test, without receipts that have a copy elsewhere

71 receipts

| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |
|---|---|---|---|---|---|
| donut | 0.840 (0.791 to 0.886) | 97% | 58% | 100% | 0.9 |
| ocr_rules | 0.235 (0.175 to 0.294) | 35% | 1% | 99% | 1.2 |
| small_adapter:4b37a24a7b4a | 0.851 (0.810 to 0.888) | 95% | 54% | 100% | 4.7 |
| small_base | 0.583 (0.532 to 0.631) | 86% | 42% | 100% | 6.1 |
| strong:Qwen/Qwen3-VL-8B-Instruct | 0.804 (0.757 to 0.846) | 91% | 54% | 100% | 10.2 |

F1 of the trained small model minus another method's:

| Minus | Difference (95% interval) |
|---|---|
| donut | +0.010 (-0.029 to +0.049) |
| ocr_rules | +0.616 (+0.546 to +0.686) |
| small_base | +0.268 (+0.221 to +0.319) |
| strong:Qwen/Qwen3-VL-8B-Instruct | +0.047 (+0.004 to +0.091) |

# test_corrected, all receipts

100 receipts

| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |
|---|---|---|---|---|---|
| donut | 0.859 (0.821 to 0.897) | 94% | 61% | 100% | 0.9 |
| ocr_rules | 0.286 (0.230 to 0.342) | 39% | 1% | 99% | 1.3 |
| small_adapter:4b37a24a7b4a | 0.870 (0.838 to 0.900) | 95% | 58% | 100% | 4.6 |
| small_base | 0.613 (0.572 to 0.651) | 88% | 46% | 100% | 6.1 |
| strong:Qwen/Qwen3-VL-8B-Instruct | 0.826 (0.793 to 0.859) | 92% | 58% | 100% | 10.2 |

F1 of the trained small model minus another method's:

| Minus | Difference (95% interval) |
|---|---|
| donut | +0.011 (-0.021 to +0.041) |
| ocr_rules | +0.585 (+0.522 to +0.646) |
| small_base | +0.258 (+0.222 to +0.295) |
| strong:Qwen/Qwen3-VL-8B-Instruct | +0.044 (+0.011 to +0.077) |

# test_corrected, without receipts that have a copy elsewhere

71 receipts

| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |
|---|---|---|---|---|---|
| donut | 0.838 (0.788 to 0.885) | 92% | 59% | 100% | 0.9 |
| ocr_rules | 0.235 (0.175 to 0.294) | 34% | 1% | 99% | 1.2 |
| small_adapter:4b37a24a7b4a | 0.855 (0.815 to 0.893) | 93% | 55% | 100% | 4.7 |
| small_base | 0.589 (0.537 to 0.636) | 85% | 42% | 100% | 6.1 |
| strong:Qwen/Qwen3-VL-8B-Instruct | 0.815 (0.773 to 0.854) | 90% | 55% | 100% | 10.2 |

F1 of the trained small model minus another method's:

| Minus | Difference (95% interval) |
|---|---|
| donut | +0.017 (-0.022 to +0.056) |
| ocr_rules | +0.620 (+0.551 to +0.690) |
| small_base | +0.267 (+0.220 to +0.318) |
| strong:Qwen/Qwen3-VL-8B-Instruct | +0.041 (-0.002 to +0.084) |
