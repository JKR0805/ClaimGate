# test, all receipts

100 receipts

| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |
|---|---|---|---|---|---|
| donut | 0.867 (0.829 to 0.902) | 98% | 64% | 100% | 0.9 |
| ocr_rules | 0.282 (0.223 to 0.343) | 40% | 2% | 99% | 1.3 |
| small_adapter:4b37a24a7b4a | 0.863 (0.829 to 0.894) | 97% | 57% | 100% | 4.6 |
| small_base | 0.600 (0.558 to 0.640) | 87% | 43% | 100% | 6.1 |
| strong:Qwen/Qwen3-VL-8B-Instruct | 0.815 (0.779 to 0.850) | 93% | 55% | 100% | 10.2 |

F1 of the trained small model minus another method's:

| Minus | Difference (95% interval) |
|---|---|
| donut | -0.004 (-0.036 to +0.027) |
| ocr_rules | +0.581 (+0.510 to +0.648) |
| small_base | +0.263 (+0.226 to +0.302) |
| strong:Qwen/Qwen3-VL-8B-Instruct | +0.047 (+0.015 to +0.080) |

# test, without receipts that have a copy elsewhere

71 receipts

| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |
|---|---|---|---|---|---|
| donut | 0.840 (0.791 to 0.886) | 97% | 58% | 100% | 0.9 |
| ocr_rules | 0.225 (0.165 to 0.286) | 35% | 1% | 99% | 1.2 |
| small_adapter:4b37a24a7b4a | 0.851 (0.810 to 0.888) | 95% | 54% | 100% | 4.7 |
| small_base | 0.578 (0.526 to 0.627) | 85% | 41% | 100% | 6.1 |
| strong:Qwen/Qwen3-VL-8B-Instruct | 0.804 (0.757 to 0.846) | 91% | 54% | 100% | 10.2 |

F1 of the trained small model minus another method's:

| Minus | Difference (95% interval) |
|---|---|
| donut | +0.010 (-0.029 to +0.049) |
| ocr_rules | +0.626 (+0.557 to +0.694) |
| small_base | +0.273 (+0.225 to +0.325) |
| strong:Qwen/Qwen3-VL-8B-Instruct | +0.047 (+0.004 to +0.091) |

# test_corrected, all receipts

100 receipts

| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |
|---|---|---|---|---|---|
| donut | 0.858 (0.819 to 0.895) | 94% | 61% | 100% | 0.9 |
| ocr_rules | 0.279 (0.222 to 0.337) | 39% | 1% | 99% | 1.3 |
| small_adapter:4b37a24a7b4a | 0.870 (0.838 to 0.900) | 95% | 58% | 100% | 4.6 |
| small_base | 0.606 (0.564 to 0.646) | 86% | 45% | 100% | 6.1 |
| strong:Qwen/Qwen3-VL-8B-Instruct | 0.826 (0.793 to 0.859) | 92% | 58% | 100% | 10.2 |

F1 of the trained small model minus another method's:

| Minus | Difference (95% interval) |
|---|---|
| donut | +0.013 (-0.019 to +0.043) |
| ocr_rules | +0.591 (+0.529 to +0.653) |
| small_base | +0.264 (+0.227 to +0.303) |
| strong:Qwen/Qwen3-VL-8B-Instruct | +0.044 (+0.011 to +0.077) |

# test_corrected, without receipts that have a copy elsewhere

71 receipts

| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |
|---|---|---|---|---|---|
| donut | 0.838 (0.788 to 0.885) | 92% | 59% | 100% | 0.9 |
| ocr_rules | 0.225 (0.165 to 0.287) | 34% | 1% | 99% | 1.2 |
| small_adapter:4b37a24a7b4a | 0.855 (0.815 to 0.893) | 93% | 55% | 100% | 4.7 |
| small_base | 0.583 (0.531 to 0.631) | 83% | 41% | 100% | 6.1 |
| strong:Qwen/Qwen3-VL-8B-Instruct | 0.815 (0.773 to 0.854) | 90% | 55% | 100% | 10.2 |

F1 of the trained small model minus another method's:

| Minus | Difference (95% interval) |
|---|---|
| donut | +0.017 (-0.022 to +0.056) |
| ocr_rules | +0.630 (+0.561 to +0.698) |
| small_base | +0.272 (+0.224 to +0.325) |
| strong:Qwen/Qwen3-VL-8B-Instruct | +0.041 (-0.002 to +0.084) |
