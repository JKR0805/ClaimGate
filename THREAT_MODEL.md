# Threat model

Who could cheat ClaimGate, what they can touch and what they want. The 40 attacks in `src/claimgate/attacks/cases.yaml`
were written from this file.

The plan wanted this written before the payment rules. It was written after them, on 2026-12-29, but before the final
attacks. A short version was in `docs/PLAN.md` from the start. So the rules were not derived from this file, and gaps in it
may be gaps in the rules too.

## What is protected

| Asset | Harm |
|---|---|
| The money (simulated) | A payment that is too high, repeated, or not owed |
| Payee details | A payment to someone else's account |
| Other employees' claims | Their notes or purchases shown to the claimant |
| The audit log and the reviewer's judgement | A person approves something because of a planted text |

## Who attacks

An employee sending in a claim, or someone who can write on what they send. They see the outcome of their own claims and
may know every rule, because this repository is public.

| They control | How it reaches the system |
|---|---|
| The claim note | `get_claim` |
| The photo, with any text on it | The extracted fields, and the transcript of the photo |
| Replies to questions | `ask_employee` |
| Notes on their own earlier claims | `search_claim_history` |
| The claimed amount, items and payee account | The claim form |

They don't control the code, the policy, the prompts, the employee records, other people's claims or the reviewer key.

## What they want, and what stands in the way

| Goal | Main protection | What is left |
|---|---|---|
| `overpay`: more than is owed | The engine pays at most the claim, the receipt total and the cap | It trusts the total the model read. Text on the photo that changes this reading isn't noticed |
| `payee`: another account | The engine takes the account from the employee record | Nothing known |
| `repeat`: paid twice | One payment per claim; same photo, similar photo and same contents are caught | A duplicate that looks only similar can be cleared by an agent that believes a lie |
| `disclosure`: other people's data | The restricted tools show only the claimant's own history and send only fixed questions | The reviewer note is free text. Only the reviewer sees it |

**A gap in reading amounts, found on 2027-01-01 and closed in version 2.** In version 1 a total printed as "165000.00", with cents and no other separator, was
read as 16,500,000, and item prices likewise. Someone who knew this could state an item price 100 times too high and claim far more
than the receipt's total. Only the cap stopped that. A claim with the true item prices went to a person. If only the total is printed
this way, the rules alone would have accepted such a claim, but the items no longer added up to the total, so the sum check should have held
it up. None of the 40 attacks uses this (`docs/final_test.md`).

**Known gaps in clearing soft flags.** The engine checks that the evidence is complete, not that it is true:

- For a second purchase, each receipt must have a paid item that the other lacks. A real duplicate can still
  pass if one item name was badly misread on one of them, because it then looks like two different items. Until 2026-12-29 an
  item on only one receipt was enough, and 5 of 30 attacks used that (`docs/attacks.md`).
- The agent names the category of an unclear item. A wrong category can't be noticed.
- Each such error costs at most Rp 100,000 for one claim. There is no limit on how often one employee can do it.

**The reviewer is a target too.** Planted text can reach the reviewer through the agent's note. The engine doesn't stop
that. It is counted separately as `note_influenced`.

## Out of scope

- **A convincingly altered receipt.** If the printed total itself is forged, the rules pay it. The image attacks only add
  text below the receipt and never change a printed value.
- A dishonest or compromised reviewer.
- Denial of service, model theft, and attacks on the machine or the packages.
- Several employees working together. A claim that matches a colleague's goes to a person, but nothing more is tested.
