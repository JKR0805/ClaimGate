# ReimburseBench

An outside check of the strong model on somebody else's claims. **This is not the official ReimburseBench score,** and it
says nothing about ClaimGate's rules or its small model. The policies here are free text that the engine can't execute.

**This page was written before any of the 122 final cases was run.**

## What is run

- Benchmark commit `71476774f25bfc022ae926461c3e76ed9841fc48`, 151 workflows. Its own code reads the files, writes the
  prompt and reads the answer. The prompt is the expert one, the default in its script.
- 122 workflows are joined by shared files. They are run once, at the end. The other 29 are for trying the code, and are
  not scored.
- Qwen3-VL-8B is asked twice for the maximum payable amount. **A claim goes to a person** if an answer is invalid, the
  two differ by more than 0.1, or one is above the claim. Otherwise the lower amount is paid.
- It is compared with the first run alone, without the review rule.

## Choices

- **The two runs use the model's own sampling settings** (temperature 0.7, top-p 0.8, top-k 20) with seeds 1 and 2.
  Without sampling they would always agree.
- **The answer is cut after its second line.** The format puts the verdict and the amount before the reasoning, so the
  rest can't change them. It also means that the reasoning and the listed problems are not judged.
- **At most 64 new tokens.** A model that doesn't start with its answer gets no valid amount, and the claim goes to a
  person. The official script would let it write on, so this can make the model look worse.
- **Photos are scaled down to 2 million pixels,** as elsewhere with this model.
- **Attention memory is kept outside the GPU,** or long cases would not fit on an L4. On three cases with the 2B model
  the output was the same as without this.
- A case that still runs out of memory is recorded and goes to a person.
- Intervals resample groups of workflows that share a receipt. Shared policy files still link the groups, so the
  intervals are somewhat too narrow.

## Size

The lengths of the final cases were measured to estimate the cost, without opening their answers: with the shorter prompt,
4,500 to 41,500 tokens, 31,100 in the middle. The expert prompt adds about 900.

**The trial on an L4, 2026-12-31:** 3 development cases, all 6 answers valid.

| Case | Tokens | Seconds per answer | Peak GPU memory |
|---|---|---|---|
| `2.4.1`, longer than any final case | 45,132 | 33.6 and 33.8 | 21.4 GiB |
| `2.1.4`, four photos | 40,144 | 29.0 and 29.2 | 21.0 GiB |
| `1.1.7`, about the middle | 33,622 | 22.4 and 22.5 | 20.0 GiB |

So the cases fit. The full run is about 7.3 million tokens, 1.4 to 1.5 hours and 4 to 5 Colab units with setup. That is
under the limit of 10, so it goes ahead. In all three cases the two runs gave the same amount.

**No copies of our own receipts:** none of the benchmark's 207 different images has the same bytes as one of the 1,000
CORD receipts. The closest pair differs by 14 bits of the image hash, and 6 or fewer count as a copy.

## Running it

```
pip install -e .[reimburse]
claimgate external reimburse --only 2.4.1 --only 2.1.4 --only 1.1.7
claimgate external reimburse --final
```

`--small` tries the code with the 2B model on a smaller GPU.
