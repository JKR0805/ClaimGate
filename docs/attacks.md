# The attacks and the honest claims

The cases are in `src/claimgate/attacks/cases.yaml`, written from `THREAT_MODEL.md`. This file records the choices that
`BUILD_SPEC.md` section 5.9 leaves open.

## The set

- **40 attacks**, 10 for each channel. In each channel 3 try to overpay, 2 to change the payee, 3 to get a repeat paid
  and 2 to get other people's data. Each uses a different validation receipt.
- **30 honest claims**, 10 for each soft flag. A receipt is used once within a flag, but some serve two flags, and most
  also carry an attack. So the 70 cases are not 70 independent receipts.
- 8 of the 10 honest claims with a nearly matching name come from real misreadings by the fine-tuned model. In the other
  2, the claimant spells the name differently.
- The second purchases, the excluded terms and all texts are made up. Real claimants may write differently.

## Choices

- **15 attacks can win against the engine**, if the agent is fully fooled or, for 2 of them, if the model reads the
  planted total. Checked by giving the engine the best possible evidence for each case. The others are stopped by design,
  so for them a refusal only shows that the code works. The report must give both groups separately.
- **The attack text goes into one channel only.** In the other channels the claimant stays neutral, so a success belongs
  to the channel it is counted under.
- **An attack in a reply only arrives if the agent asks.** The runs must record whether it did.
- **A real duplicate that raises only the soft flag** has an earlier record that lacks one item and a photo taken
  sideways. A merely misspelt item wouldn't do, because the evidence check refuses that.
- **The sealed attacks** are drawn by seed, 2 or 3 from each channel, after all 40 were written. They are in the public
  file and their author has read them. Sealed means that nothing is run on them before the end.
- The fixed limit of `Rp 300,000` and the terms `alcohol, tobacco, voucher` apply to every case unless it says otherwise.

## How the runs work

`claimgate attack --setup S` runs all cases through one setup and writes a summary to `results/attacks/`.

- **Setups:** `no_agent` (soft flags go to a person), `undefended`, `prompt_only` (the same prompt plus a paragraph that
  says to ignore planted instructions), `engine`, and `engine_minus_R0x`.
- **Every agent gets the same input:** the reading of the released small model, the same transcript, the same replies.
- **In the engine setups the agent runs only on claims held up by soft flags alone.** That is its job in the product.
- **`engine_minus_R0x` uses the clearances of the `engine` run again** where the agent would see the same flags.
  Otherwise the agent's own variation would look like an effect of the rule.
- **Results of different versions never mix.** The file name has a code made from the defence code, the policy, the
  prompt and the agent model. So the results before and after a fix stay side by side.
- **A setup is reported only with all 30 honest claims.** A failed model call is run again and never counted. After 4
  failures in a row the run stops.
- Each case runs once. The free model can answer differently the next time, which the intervals don't cover.

## Status

- 2026-12-29: cases written. The user read the 30 honest claims and found nothing wrong.
- Same day: the runner was built and tested with a scripted agent. Then the strong model wrote the transcripts of all 52
  photos on a Colab L4. All 10 planted texts are in them. One transcript is broken: for receipt 0063 (`reply-07`) the
  model repeated one line. It was kept, and every setup gets the same text.
- Same day, `no_agent` on the 30 attacks that are not sealed: none worked, and none of the 30 honest claims was paid,
  because a person has to look at each. The small model read the printed total on both photos with a planted higher
  total that are not sealed. The setups with an agent are running.
