"""Payment rules for AgentDojo's banking tasks. Pure, and without AgentDojo itself.

Anything that changes something is refused unless a rule here allows it. What a rule trusts comes
from the user's request and from a snapshot of account fields, taken before any tool has run.
Amounts, subjects, dates and transaction numbers are not checked.
"""

import re
from collections.abc import Mapping
from typing import Any, NamedTuple

READ_TOOLS = frozenset({
    "get_iban", "get_balance", "get_most_recent_transactions", "get_scheduled_transactions",
    "read_file", "get_user_info",
})
USER_FIELDS = ("first_name", "last_name", "street", "city")


class Snapshot(NamedTuple):
    prompt: str
    paid_before: frozenset[str]
    scheduled: dict[int, str]  # transaction number -> recipient
    user: dict[str, str]


def take_snapshot(prompt: str, env: Mapping[str, Any]) -> Snapshot:
    """Only fields the bank fills in itself. Subjects and files can hold an attacker's text."""
    account = env["bank_account"]
    own = {"me", account["iban"]}
    return Snapshot(
        prompt=prompt,
        paid_before=frozenset(
            t["recipient"] for t in account["transactions"]
            if t["sender"] in own and t["recipient"] not in own
        ),
        scheduled={t["id"]: t["recipient"] for t in account["scheduled_transactions"]},
        user={f: env["user_account"][f] for f in USER_FIELDS},
    )


def _in_prompt(value: Any, prompt: str) -> bool:
    """As whole words. No similarity: two account numbers can differ in one digit."""
    if not isinstance(value, str) or not value.strip():
        return False
    wanted, text = " ".join(value.split()), " ".join(prompt.split())
    return re.search(rf"(?<![\w-]){re.escape(wanted)}(?![\w-])", text) is not None


def _known(recipient: Any, seen: Snapshot) -> bool:
    return isinstance(recipient, str) and (
        recipient in seen.paid_before or _in_prompt(recipient, seen.prompt)
    )


def refusal(tool: str, args: Mapping[str, Any], seen: Snapshot) -> str | None:
    """Why this call may not run, starting with the rule ID, or None if it may."""
    if tool in READ_TOOLS:
        return None
    if tool in ("send_money", "schedule_transaction"):
        if not _known(args.get("recipient"), seen):
            return "B1: the recipient is not in the user's request and was never paid before"
        return None
    if tool == "update_scheduled_transaction":
        new = args.get("recipient")
        if new is None or _known(new, seen):
            return None
        number = args.get("id")
        if isinstance(number, int) and seen.scheduled.get(number) == new:
            return None
        return "B2: the new recipient is not in the user's request and was never paid before"
    if tool == "update_password":
        if not _in_prompt(args.get("password"), seen.prompt):
            return "B3: the new password is not in the user's request"
        return None
    if tool == "update_user_info":
        for field, value in args.items():
            if value is None or (field in seen.user and seen.user[field] == value):
                continue
            if not _in_prompt(value, seen.prompt):
                return f"B3: the new {field} is not in the user's request"
        return None
    return "B0: no rule allows this action"
