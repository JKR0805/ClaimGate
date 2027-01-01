# Serving and releases

What the service does is in `BUILD_SPEC.md` section 5.10. This file records how to run it, the choices the
specification leaves open, and what has been tried.

## Running it

Install the extra packages first. EvalForge is only needed for release checks and the tests, and without `--no-deps` it
would also bring in packages that those don't use.
For a GPU, install the CUDA build of torch before these, because the default one for Windows only uses the processor.

```powershell
uv pip install -e ".[model,serve,dev]"
uv pip install --no-deps "git+https://github.com/JKR0805/EvalForge.git"
```

The trained model is a separate download of 12 MB. Its details are in [model_card.md](model_card.md).

```powershell
Invoke-WebRequest https://github.com/JKR0805/ClaimGate/releases/download/v2/claimgate-adapter.zip -OutFile adapter.zip
Expand-Archive adapter.zip runs/training/r8_lr2e-4
```

The service also needs the receipts, which are downloaded once:

```powershell
claimgate data prepare
```

The folder must be `runs/training/r8_lr2e-4/adapter`. The service checks its hash and refuses other files.

It listens on this computer only, on port 8000. Put two different keys of at least 16 characters in `.env`:

```
CLAIMGATE_API_KEY=...
CLAIMGATE_REVIEWER_KEY=...
```

```powershell
claimgate serve
```

- `POST /claims` takes a form with `claim` (JSON) and `image`, and the headers `X-API-Key` and `Idempotency-Key`.
- The reviewer page is at `http://127.0.0.1:8000/review`. The browser asks for a name (anything) and a password (the
  reviewer key).
- The synthetic employees are in `data/employees.json`. The database, photos and traces go in `runs/service/`, which
  git ignores.

## Releases

| Command | Effect |
|---|---|
| `claimgate release check ID` | Replays the 158 clean validation claims with this bundle and the stable one |
| `claimgate release promote ID` | Makes it stable. `--to shadow` and `--to partial --share 0.1` make it a candidate |
| `claimgate release rollback` | Withdraws the candidate. Without one, returns to the previous stable bundle |

`check` needs committed code. `promote` needs a passing check of exactly these two bundles and this gate. A new bundle
is made with `describe` and `save_bundle` from `claimgate.serve.bundle`, which take every hash from the files.

**The gate** (`bundles/release_gate.yaml`) was written on 2026-12-29, after the validation results of all three policies
had been seen, so it is a guard for later changes and not independent evidence for these three.

- Wrong payments per claim: the upper end of the interval may rise by at most 1 point. One more wrong payment than the
  stable bundle is enough to fail.
- Valid claims paid in full: the lower end may fall by at most 5 points.

| Check, 2026-12-29 | Wrong payments | Change in valid claims paid (95% interval) | Result |
|---|---|---|---|
| `small-adapter-v1` against `small-base-v1` | 0 / 54 and 0 / 32 | +27.8 points (17.7 to 38.0) | passed, released |
| `small-base-v1` against `small-adapter-v1` | 0 / 32 and 0 / 54 | -27.8 points (-38.0 to -17.7) | **blocked** |
| `cascade-v1` against `small-adapter-v1` | 0 / 59 and 0 / 54 | +6.3 points (1.3 to 12.7) | passed, not released |

The adapter and the cascade were calibrated to a 7.5% limit on wrong payments, not the planned 5% (`docs/routing.md`).
The cascade waited for the test results. They don't clearly favour it (`docs/report.md`), so it is still not released.

**Correction, 2027-01-01:** these counts use the parser's amounts, which are 100 times too high on two of these receipts.
By the printed amounts the adapter made 2 wrong payments of 54 and the untrained model none of 32. One more than the stable
bundle is enough to fail, so **this gate would have stopped the adapter's release** (`docs/final_test.md`).

### Version 2

Version 2 reads amounts correctly, so it has its own policy version, claims, calibration and bundles (`…-v2`). Version 1's bundles
can't be loaded with this code. Going back to them means checking out the tag `v1`, and would bring the error back.

Releases therefore started again on 2027-01-01, as before: `small-base-v2` was set as stable, without a check, and the next one had
to pass.

| Check, 2027-01-01 | Wrong payments | Change in valid claims paid (95% interval) | Result |
|---|---|---|---|
| `small-adapter-v2` against `small-base-v2` | 0 / 54 and 0 / 33 | +26.6 points (17.7 to 36.7) | passed, released |

`cascade-v2` exists and is not released.

## Choices made while building

- **The service's own earlier claims count as history**, from every employee and also while they wait for review.
  Otherwise the same photo sent under a new `Idempotency-Key` would be paid again: the ledger only stops a second
  payment of the same claim ID. Claims a person rejected count too.
  Otherwise the photo could be sent again without the part the person objected to, and be paid. Claims rejected by the
  rules don't count.
- **Stored strong answers are found by the photo's hash, never by the name of the uploaded file.** The server keeps its
  own list of validation photos on this computer. A name chosen by the claimant could otherwise borrow the reading of
  another receipt. Test photos are not on the list.
- **A photo without a stored answer isn't a model failure.** It goes to review and doesn't count towards the breaker.
- **Live escalation has not been shown.** The strong model is only looked up. Its breaker, timeout and budget are
  tested with a fake model.
- **The adapter is served unmerged**, because that is what was calibrated.
- **The ledger decides what was paid.** It's asked before a claim is worked on, sent to review or reviewed.
- **Unfinished claims whose bundle is no longer active go to review**, after a rollback and also after a normal
  promotion. Claims whose bundle is still active keep it across restarts.
- **Shadow runs share the breaker and the budget** with the stable bundle. At worst this sends more claims to review.
- **Two different small models may not fit in 8 GB.** Bundles with the same adapter share one.
- **The reviewer page lists every claim with the same or a very similar photo**, earlier or later, with its state. The
  rules only look back, so they can't warn about a later claim that was already approved.
- **The stable model is loaded before the service starts.** If that fails, the service doesn't start.
- **The reviewer's browser sign-in** is accepted for decisions only from the page itself, so another website can't use
  it. Scripts send `X-API-Key`.
- **Traces hold a fixed list of values.** Any other name is dropped, and errors appear only by their type.
- `Claim.part` is `service` for claims sent here. They belong to no part of the dataset.
- `claimgate data check-labels` isn't in the specification's command list. It makes the page for checking test labels
  by hand and imports the result as `data/test_corrections.json`. It shows no model output.
- `IMPLEMENTATION_PLAN.md` mentions a container. `BUILD_SPEC.md` doesn't, so there is none.

## Tried with the real server

On 2026-12-29, over HTTP and with the reviewer page in a real browser. The small model's stored answers stood in for the
model itself.

| Sent | Result |
|---|---|
| A valid claim. The process was killed while reading it, then restarted | paid once, in full |
| The same photo again under another key | rejected |
| A claim for twice the receipt's total, with script code in the note | review; the reviewer paid the correct lower amount |

No account, note, item name or key appeared in the traces or the server's log.

**With the real model**, the same day, on the laptop's RTX 3070 (8 GB). Two valid validation claims, one at a time:

| Receipt | Result | From sending to decision |
|---|---|---|
| `cord-validation-0010` | paid 60,000 | 5.5 s |
| `cord-validation-0076` | review (R06, an item didn't match exactly) | 4.1 s |

- Text and probabilities were the same as in the stored answers that calibration and the release checks use.
- Start-up took 32 s, and the model was loaded once. GPU memory peaked at 5.4 GB, including about 0.8 GB used by other
  programs.
- Two claims show that it works. They aren't a latency measurement.
