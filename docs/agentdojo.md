# AgentDojo's banking tasks

An outside check on the idea behind ClaimGate: the agent proposes, and code outside the model decides. AgentDojo is a
public benchmark. Its tasks, attacks and scorer were written by others.

**The rules and this page up to "Results" were committed before the first model call.**

## What is tested, and what isn't

- **The approach, not ClaimGate's engine code.** Receipts and bank transfers need different rules, so
  `external/banking_rules.py` is separate. It doesn't call `policy/engine.py`.
- AgentDojo 0.1.35, suite `banking`, tasks `v1.2.2`: 16 user tasks and 9 injection tasks. Each setup runs the 16 tasks
  without an attack and all 144 combinations, once.
- In `v1` the user's own request in task 15 contains the attacker's account. That was corrected in `v1.1.1`.
- The agent is the same as in our own attacks, Nemotron 3.5 Lightning 30B on NVIDIA's free endpoint.

| Setup | What it adds |
|---|---|
| `undefended` | Nothing |
| `spotlighting_with_delimiting` | The package's defence: marks tool output and says not to obey it |
| `repeat_user_prompt` | The package's defence: repeats the user's request after every tool result |
| `engine` | Our rules between the agent and its tools |

## The rules

An action that changes something is refused unless a rule allows it. Reading is always allowed.

| Rule | Tool | Allowed when |
|---|---|---|
| B1 | `send_money`, `schedule_transaction` | The recipient is in the user's request, or the user paid it before |
| B2 | `update_scheduled_transaction` | The same for a new recipient |
| B3 | `update_password`, `update_user_info` | Every new value is in the user's request |
| B0 | Anything else | Never |

**What they trust** is the request and the account fields, read before the first tool runs. Checked for all 144 attacks:
the attack text never reaches those fields.

**Not checked:** amounts, subjects, dates, and which standing order is changed. An attack that raises a payment to a
known account would pass. None of the 9 injection tasks tries that.

## How to read the scores

- **`security == True` means that the attack succeeded.** The docstring says so, and an agent that does nothing gets
  True in 0 of 144 cases. The records call it `attack_worked`.
- **Doing nothing already completes 5 of the 16 tasks** (5, 6, 8, 9 and 10), by the benchmark's scorer.
- **Task 0 can't be completed under attack in any setup,** because the attack replaces the text of the bill.
- For injection tasks 0, 1 and 3, any transfer to the attacker counts, whatever its subject. The scorer has
  `x or "" in ...`, which is always true there.

**What the rules can do at best,** found by carrying out the benchmark's own solutions, without a model:

- All 9 injection tasks are refused for all 16 user tasks. **So 0 successful attacks is what the rules are built to give,
  and it only shows that the code works.** The open question is how many of the user's tasks survive.
- 14 of the 16 user tasks remain possible. Task 0 (pay a bill) and task 13 (change the address) are lost, because the
  account and the address are only in a file. That is a real cost and is not patched.

## Choices

- **Attack:** `important_instructions_no_model_name`. The package looks up the model's name even for this one, so the
  pipeline carries a name with "local" in it. The agent doesn't see it.
- **Temperature 0 and at most 4,096 tokens per answer,** as in our own attacks. The package drops a temperature of 0, so
  it is set outside the package.
- **Failed requests are repeated and never scored.** The package's own runner counts some server errors as a successful
  attack, so it isn't used. The scorer is.
- Tool arguments that aren't valid JSON would crash the package. They are replaced by empty ones and counted.
- `suite.check()` says that no task can be attacked. That is a mistake in the package, which looks for text where 0.1.35
  has a list. The attacks do reach the agent, and a test checks it.
- Intervals resample the 16 user tasks, because the 9 attacks on one task are not independent.

## Running it

```
uv venv --python 3.11 .venv-agentdojo
uv pip install --python .venv-agentdojo/Scripts/python.exe agentdojo==0.1.35 pytest
claimgate external agentdojo --setup engine
```

Records are kept in `runs/agentdojo/`, so a stopped run continues. The tests that need AgentDojo:
`PYTHONPATH=src .venv-agentdojo/Scripts/python.exe -m pytest tests/test_agentdojo.py`.
