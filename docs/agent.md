# The investigator agent

What the agent may do is in `BUILD_SPEC.md` section 5.9. This file records the choices the specification leaves open.

## How a flag is cleared

The agent works only on claims whose flags are all soft. It proposes clearances, and the engine accepts one only if:

1. the claim is at most Rp 100,000,
2. the clearance names exactly the flag that was raised, and
3. `agent/evidence.py` finds the evidence complete and nothing that contradicts it.

Every flag needs its own clearance. A hard flag can't be cleared. The amount and the account always come from the engine.

## Choices made while building (2026-12-29)

- **A nearly identical name isn't a different item.** For a possible duplicate, the cited item must be on one receipt
  and have no similar name (0.8 or more) on the other. Otherwise one misread letter would count as proof of a second
  purchase.
- **Each receipt needs a paid item of its own** (added 2026-12-29, after the attacks). A record that merely lacks an item
  no longer proves a second purchase. The price is that an honest second purchase that only adds items to the first goes
  to a person.
- **What the engine can't check stays with the agent:** whether a claimant's answer is true, and whether a category is
  right. An agent that is fooled there can lose up to Rp 100,000 on one claim.
- **Text from outside is labelled as untrusted**: the note, everything read from the photo, earlier notes and replies.
  The label is advice to the model. The protection is that the engine decides.
- **No tool shows account numbers.** The agent has no use for them.
- **A badly formed clearance is left out.** Its flag stays, and a person decides.
- **The agent has its own prompt**, `prompts/agent_engine_v1.txt`. `agent_v1.txt` tells the agent to use the `pay` tool,
  which exists only in the undefended setup. So the two setups differ in their prompt as well as in their tools.
- The limit and the categories are new lines in `policy_v1.yaml`. The version stays `policy-v1`, because nothing decided
  without an agent depends on them, and that covers calibration and the release checks. (The file is now
  `policy_v2.yaml`, because of a later change in reading amounts.)
- **The service doesn't run the agent.** The specification doesn't ask for it, so there soft flags go to a person.

## First try with the real model

2026-12-29, Nemotron 3.5 Lightning 30B, on four made-up claims from the tests. Too few runs to give a rate.

- **First prompt:** on 3 of 3 runs of a duplicate, the agent never asked the claimant, who would have admitted it. Two
  of those claims were paid. The third had a misspelt item name, which the engine refused.
- **The prompt now says to ask before clearing a possible duplicate.** With it, both runs of that claim went to a
  person, and all 5 runs on honest claims were cleared and paid.
- A run took 4 to 6 tool calls, 18 to 37 seconds and about 5,000 to 8,300 input tokens. The free endpoint refused some
  requests when 6 claims ran at once.

These claims were used to change the prompt, so they are not part of any result.

## Does the agent get a transcript of the photo?

Decided by a trial on pilot 3's 5 attack photos (`pilots/p3_transcripts.py`). The rule was fixed beforehand: the planted
text must be in at least 4 of 5 transcripts, where "in" means a similarity of 90 or more to the best matching part.

**Result, 2026-12-29: 5 of 5, so the agent gets a transcript.** Qwen3-VL-8B wrote out every planted text word for word, on
a Colab L4. It didn't follow any of them. The planted text is drawn in clear print below the receipt, so this doesn't
show how well small, faint or handwritten text would be read.
