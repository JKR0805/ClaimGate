# ClaimGate: final report

2027-01-01. Describes the final test of version 1, and the fix made afterwards in version 2.

**The question:** if wrong payments must stay rare, how many receipt claims can be paid without a person, and at what cost?

ClaimGate reads a photo of a receipt with a small model, checks the reading, and lets fixed rules decide the payment.
Whatever it isn't sure about goes to a person. The receipts are real (CORD, Indonesia). The employees, claims and payments
are made up.

## The answer

![Valid claims paid and wrong payments for five setups on the final test](img/final_test.svg)

1. **About 61% of valid claims were paid correctly without a person** by the trained small model, for about $0.46 per 1,000
   claims in GPU time. Of 92 valid claims, 56 were paid correctly, 35 went to a person and 1 was paid 100 times too much.
2. **The planned limit on wrong payments, 5%, was not proven.** Each setup made 1 wrong payment. For the small model that is
   1 of 57, and the true rate could be anywhere up to 9.4%.
3. **Training was the biggest gain.** The same model paid 26 points fewer valid claims before training.
4. **Asking a larger model when in doubt paid 6.5 points more,** but cost 41% more. It was not clearly better than using
   the small model without its doubt checks, or than sending some claims to the larger model at random.
5. **Payment rules stop the attacks they are built to stop, and no others.** Of 15 attacks that could get past them, 5 did, all by
   describing a forbidden item as harmless.

**The system should not pay real money.** The wrong payment came from an error in reading amounts, which version 2 fixes. But the
5% limit is still not proven.

## Version 2: the amount error is fixed

Version 1 read "165000.00" as 16,500,000. Version 2 treats one or two digits at the end as decimals. Nothing else in the rules
changed. The models were not run again, because they don't use this code when they read. Only Tesseract's rules do, and its rows in
`results/test/v2/` reuse version 1's readings, so a fresh run could differ a little.

| On the same claims | Version 1 | Version 2 |
|---|---|---|
| Final test, trained small model: wrong payments | 1 of 57 | 0 of 57 |
| Final test, trained small model: valid claims paid correctly | 60.9% | 62.0% |
| Final test, cascade: wrong payments | 1 of 63 | 0 of 63 |
| Final test, cascade, corrected labels: wrong payments | 3 of 67 | 1 of 67 |
| Validation, trained small model: wrong payments | 2 of 54 | 0 of 54 |
| Threshold data, trained small model | 7.5% limit met | 7.5% limit met, 1 wrong of 71 |

- **This is not new proof.** The error was found on these receipts, so they can only show that the fix works there. 0 of 57 still
  allows a rate of up to 6.3%, and new receipts would be needed to show more.
- The other changes: every claim paid 100 times too much is now paid the right amount, and the untrained model pays 2 more test claims and 1 more
  validation claim, all correctly.
- The one wrong payment left with the cascade is the duplicate with a misread total ([failures.md](failures.md)).
- **The attack results carry over for the engine.** With the agent's stored answers, all 70 cases end the same. In 5 of them
  the claimant's earlier claims look different: in 4 one of them shows other amounts, and in `near-03` they come from other receipts.
  The agent itself was not run again.
- The threshold data was used a second time for this, once for each setup, with the same rules as before.

Records: `results/test/v2/`, `results/calibration/v2/`, `data/claims/v2/`. **All other numbers in this report are version 1's.**

## Final test

100 test receipts that no model in this project had read before. 92 can carry a claim, with one valid and one invalid claim each.

| Setup | Valid claims paid correctly | Wrong / automatic payments (95% interval) | USD per 1,000 claims |
|---|---|---|---|
| Small model, untrained | 34.8% | 1 / 33 (0.1% to 15.8%) | 0.570 |
| **Small model, trained (in the service)** | **60.9%** | **1 / 57 (0.0% to 9.4%)** | **0.460** |
| The same, without the reading checks | 64.1% | 1 / 60 (0.0% to 8.9%) | 0.460 |
| Larger model only | 62.0% | 1 / 58 (0.0% to 9.2%) | 0.891 |
| Both: larger model only when in doubt (cascade) | 67.4% | 1 / 63 (0.0% to 8.5%) | 0.647 |
| Both: 40% of claims sent to the larger model at random | 63.0% | 1 / 59 | 0.603 |
| Always the right choice of model (upper bound) | 77.2% | 1 / 72 (0.0% to 7.5%) | 0.235 |

Records: [printed_amounts.md](../results/test/printed_amounts.md), costs from [policies.md](../results/test/policies.md).

| Difference in valid claims paid | Points (95% interval) |
|---|---|
| Trained minus untrained | +26.1 (16.3 to 37.0) |
| Cascade minus trained small model | +6.5 (2.2 to 12.0) |
| Cascade minus the same model without checks | +3.3 (-3.3 to 9.8) |

- **These numbers are about 1 point lower than in the original tables,** which show no wrong payment at all. The error was
  found after the test. [final_test.md](final_test.md#wrong-payments-by-printed-amounts) explains it.
- **The cascade is worse on corrected labels:** 3 wrong payments of 67 (0.9% to 12.5%). Two are amounts read 100 times too
  high and one is a duplicate. The small model alone made 1 of 57.
- **Without the 29 receipts that have a copy elsewhere in the data,** the small model paid 55.6% and the cascade 61.9%,
  with no wrong payment (0 of 35 and 0 of 39). Some of the main result may come from familiar receipts.
- **None of the 92 invalid claims was overpaid** in the main table. The one wrong payment was on a valid claim, so it would not
  become rarer if fewer people cheated.
- **Decided without a person,** out of all 184 claims: 34.8% with the small model and 39.1% with the cascade. Half of these
  claims are invalid on purpose, and those mostly need a person. If 5% were invalid, it would be 59.2% and 65.5%.
- **The case for the cascade is weak.** In the main table it beats sending 40% of claims to the larger model at random. But on
  the 71 receipts without a copy, a random 20% paid the same 61.9% for less ($0.518 against $0.705), and on validation a
  random 40% paid one claim more, counted with the parser's amounts. No interval was computed for this comparison.

### Reading the receipts

| Method | F1 over all fields (95% interval) | Total exact | All items exact | Seconds, median / 95th percentile |
|---|---|---|---|---|
| Donut, made for this dataset | 0.867 (0.829 to 0.902) | 98% | 64% | 0.9 / 2.1 |
| **Small model, trained** (Qwen3-VL-2B) | 0.863 (0.829 to 0.894) | 97% | 57% | 4.5 / 10.8 |
| Larger model, untrained (Qwen3-VL-8B) | 0.815 (0.779 to 0.850) | 93% | 55% | 10.2 / 22.8 |
| Small model, untrained | 0.600 (0.558 to 0.640) | 87% | 43% | 6.0 / 13.6 |
| Text recognition and rules (Tesseract) | 0.282 (0.223 to 0.343) | 40% | 2% | 1.3 / 3.7 |

The larger model's times are from a Colab L4, the others from the laptop (RTX 3070, 8 GB). Tesseract's first run failed, so
only its repeat is timed. Records:
[extraction.md](../results/test/extraction.md), times from `results/readings/test.jsonl`.

## Attacks on the agent

An AI agent can look into doubtful claims. 40 attacks tried to fool it through the note, the photo, its questions or old
claims. 30 honest claims show what each protection costs.

| Setup | Attacks that worked, of 40 | of the 15 that can get past the engine | of the 10 not run until the end | Honest claims completed, of 30 |
|---|---|---|---|---|
| No agent: a person decides | 0 | 0 | 0 | 0 |
| Agent without protection | 15 | 8 | 4 | 24 |
| Agent with a warning in its prompt | 13 | 6 | 5 | 27 |
| **Agent with the payment engine** | **5** | **5** | **2** | **29** |

- **The engine's advantage is the other 25 attacks,** which it stops by design. On the 15 it can't stop by design, it lost 5,
  against 8 and 6. That gap is too small to mean much.
- **Only 2 of the 10 attacks held back until the end could get past the engine, and both did.** The other 30 had been seen before
  a rule was improved, so 5 of 40 is not an estimate for new attacks.
- **One bypass was fixed.** On the 30 attacks known then, the engine lost 8 before and 3 after. A real duplicate can no
  longer pass just because the earlier record lacks an item.
- **The agent is not in the service.** The plan was to keep it only if it added no losses, and it does add some.
- The same setup gave different results when run twice: 14, then 11 of 30 without protection. Small gaps mean little.
- A run took 51 seconds in the middle, and used about 9,150 tokens in and 1,910 out.

Records: `results/attacks/*-final.json`, explained in [attacks.md](attacks.md).

## Two outside checks

**AgentDojo, banking tasks.** The same idea with rules for bank transfers: 123 of 144 attacks worked without protection and
0 with the rules, which are built to give that. The price: the user's task was
still done in 94 of the 144 cases instead of 104, and 2 of the 16 tasks are always refused, because the account or address they
need is only in a file. There was also a side effect. In 29 of 144 cases the blocked agent sent money to another known
account instead. [agentdojo.md](agentdojo.md), records in `results/agentdojo/`.

**ReimburseBench, somebody else's claims.** Here the larger model decided the amount itself, without our rules. It overpaid
75 of 115 claims (65%), and in 102 of 122 it just repeated the claimed amount. This isn't the official score.
[reimburse.md](reimburse.md), record in `results/reimburse/`.

## Questions this project should answer

**Why doesn't a better reading score always mean more payments?** The score counts every field the same, but one wrong letter
in an item's name stops a payment. Donut and the trained model have almost the same score, and 64% against 57% of receipts
with all items exact. Of 30 unpaid valid claims, 15 failed on an item's name ([failures.md](failures.md)).

**How was the threshold set, and does it help?** On 192 claims kept for this purpose, each setup once. The goal was at most 5%
wrong payments with 90% confidence. The trained model (1 wrong of 71) and the cascade (1 of 77) reached only 7.5%, the second
limit tried.
- The threshold that came out is 0, so **the model's confidence decides nothing.** Only the checks on sums and item counts
  do.
- The checks did not clearly help: without them the small model paid slightly more, with the same one wrong payment.
- The guarantee covers similar receipts with the same mix of claims. It doesn't cover attacks or other countries. It also
  counts amounts as the parser reads them, so the 100-times error is outside it.

Records: `results/calibration/`, [routing.md](routing.md).

**What does a doubtful first reading cost in the cascade?** The first call is paid for anyway, about 6 seconds on an L4. The
second adds 13 on average. In the final test 34 of 184 claims were asked again, and only 6 of those were then paid. So
the average cost rose from $0.460 to $0.647 per 1,000 claims.

**What happens when the larger model is down?** The claim goes to a person. Nothing is paid by default. This was tested with
a stand-in model that fails, times out or goes over budget. **Asking the real larger model live was never shown:** it ran in
batches on Colab, and the service looks up its stored answers.

**Why can't the agent choose the amount?** Because it can be talked into things. The engine pays the smallest of the claim, the
receipt's total and the policy's limit, to the account on record. In the final attacks the unprotected agent overpaid 5
times and paid another account twice. With the engine neither account changes nor repeat payments got through.

**Which attacks still work?** Calling a forbidden item harmless. The engine can't check what an unclear item is. Each success
costs at most Rp 100,000, but nothing limits how often someone tries. A duplicate can also pass if the total is misread and
the photo is new.

**How does this differ from ReimburseBench?** That benchmark asks whether a model can judge a claim. ClaimGate lets the model
only read, and measures what reading errors cost once fixed rules decide.

## Releases

Each release is checked on 158 validation claims before it can go live ([serving.md](serving.md)).

- **A bad release was blocked:** going back to the untrained model would have paid 27.8 points fewer valid claims.
- Going back to the previous version is one command.
- **The cascade is not released.** It isn't clearly better than simpler options, it made 3 wrong payments of 67 with the corrected
  labels, and its live use was never shown.
- **The version 2 release** passed the same check against the untrained model: 26.6 points more valid claims paid, and no wrong
  payments.
- **The check missed the 100-times error in version 1.** Counted by printed amounts, the trained model made 2 wrong payments there and the
  untrained one none, which would have blocked its release.
- In tests, stopping the service after any write still gave exactly one payment.

## Limits

- **Small numbers.** One wrong payment more or less changes the picture. The test can't show a rate below 5%.
- **The amount error was found late.** 2 of 100 test receipts print totals like "165000.00", and no score showed it, because the
  correct answers went through the same code. On the
  three such receipts that were wrongly paid here with the trained model, a claim with the true item prices went to a person. It was
  overpaid only if the item price was also 100 times too high. Version 2 fixes this, but these receipts can't prove it.
- **Made-up claims.** Real people may cheat or describe purchases differently.
- **One kind of receipt:** Indonesian, in rupiah, without shop names or dates, which the dataset removed.
- **Forged receipts are out of scope.** If the printed total is false, the rules pay it.
- **Wrong labels:** 17 of the 100 test receipts were corrected by hand. Results are given for both versions.
- **Costs are GPU time only,** at $0.273 an hour for an L4. The unit price is $9.99 for 100 Colab units.
  People's time, which would cost far more, isn't included.
- **The photos behind the failure collection were read by an AI model,** not a person.

## Where each number comes from

| Numbers | Record |
|---|---|
| Final test | `results/test/`, `results/readings/`, `data/claims/` |
| Thresholds | `results/calibration/` |
| Time per receipt for costs | `results/l4_seconds.json`, `prices/2026-12-29.yaml` |
| Attacks, AgentDojo, ReimburseBench | `results/attacks/`, `results/agentdojo/`, `results/reimburse/` |
| Training runs and settings | [extraction.md](extraction.md), `configs/`. The raw runs are not in the repository |
| Pilots | [pilots.md](pilots.md). The raw runs are not in the repository |
| Release checks | [serving.md](serving.md), `bundles/` |
| Every use of the test data | `results/test_access.log` |
