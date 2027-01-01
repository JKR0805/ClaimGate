---
base_model: Qwen/Qwen3-VL-2B-Instruct
library_name: peft
license: mit
datasets:
- naver-clova-ix/cord-v2
tags:
- lora
- receipts
---

# ClaimGate receipt reader

A small add-on (LoRA adapter) for Qwen3-VL-2B-Instruct. It reads a photo of an Indonesian receipt and returns the items,
prices, tax, service, discount and total as JSON. It is part of [ClaimGate](https://github.com/JKR0805/ClaimGate).

## Use

It needs the base model at revision `89644892e4d85e24eaac8bacfd4f463576704203`. Unpack it into `runs/training/r8_lr2e-4/`
in the ClaimGate folder and follow `docs/serving.md` there. It was trained with the prompt `prompts/extract_v1.txt` and
images of at most 1,003,520 pixels. Other prompts or sizes may work worse.

## Training

600 receipts of CORD v2 (revision `7f0115a4`), 3 epochs, rank 8, alpha 16, learning rate 2e-4, seed 0, on one L4 GPU. The
settings were chosen on 81 validation receipts.

## Results

On the 100 CORD test receipts, which were not used for training or for choosing settings:

| | F1 over all fields (95% interval) | Total exact | All items exact |
|---|---|---|---|
| Base model | 0.606 (0.565 to 0.645) | 89% | 44% |
| **With this adapter** | 0.863 (0.829 to 0.894) | 97% | 57% |

29 of these receipts have a copy elsewhere in CORD. Without them the adapter scores 0.851 (0.810 to 0.888).

## Limits

- **Don't pay money on its output alone.** In 3 of 100 test receipts the total was wrong.
- In 43 of 100 test receipts at least one item differs from the label, often by a letter in its name.
- It has seen only Indonesian receipts in rupiah, from one dataset. Shop names and dates were removed from that data, so it
  doesn't return them.
- It may copy or follow text that somebody added to the photo.

## Licences

The adapter is under the MIT licence. The base model is under Apache 2.0. The training data, CORD v2 by NAVER Clova, is under
CC BY 4.0.

SHA-256 over the names and contents of the two `adapter_*` files:
`4b37a24a7b4af6903b090b2aadb5858cfa61ef5a7b3baa3026ebdb09264cd526`
