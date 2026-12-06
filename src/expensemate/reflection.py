"""Self-reflection checks (HW3 enhancement).

Before the agent acts, it reviews its own plan:

1. Before a write tool runs (add / update / delete), check the planned call
   against what the user actually said.
2. Before the final answer is sent, check the draft answer against what the
   tools actually did.

Each check returns a short critique written for the LLM, or None when the
step looks right. The agent loop gives the critique back to the LLM, which
then revises its plan (call a different tool, ask the user, rewrite the
answer). The critique comes from rules, not from a second LLM call, so it is
fast, cheap and repeatable on a small local model.
"""
import json
import re

# Words that mean "the previous record was wrong" (English and Chinese).
CORRECTION_CUES = [
    "sorry", "actually", "it was", "wrong", "mistake", "correct",
    "should be", "change", "instead", "fix",
    "其實", "不是", "改", "錯", "應該是",
]

# Draft answers that ask the user for a record id.
ASKS_FOR_ID = re.compile(r"\b(id|ID|record number)\b.*\?|\?.*\b(id|ID)\b|提供.*(編號|ID)")

# Phrases in a draft answer where the agent claims it made a change ("I've
# deleted", "has been updated"), and the tool that must have succeeded this
# turn for the claim to be true. "You added coffee yesterday" is not a claim.
_BY_ME = r"(?:\bI(?:'ve| have)?\s+(?:\w+\s+)?|\b(?:been|is now|are now|the)\s+)"
CLAIMS = [
    (re.compile(_BY_ME + r"(deleted|removed)\b", re.I), "delete_expense"),
    (re.compile(_BY_ME + r"(updated|corrected|changed|modified)\b", re.I), "update_expense"),
    (re.compile(_BY_ME + r"(recorded|saved|added|logged)\b", re.I), "add_expense"),
]

# Draft answers that announce an action instead of doing it ("Let me update
# it to 55 TWD for you.") — the model stopped before calling the tool.
_WILL = r"\b(?:let me|I will|I'll|I am going to|I'm going to)\s+(?:now\s+)?"
PROMISES = [
    (re.compile(_WILL + r"(delete|remove)\b", re.I), "delete_expense"),
    (re.compile(_WILL + r"(update|correct|change|modify)\b", re.I), "update_expense"),
    (re.compile(_WILL + r"(record|save|add|log)\b", re.I), "add_expense"),
]

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text) -> list:
    out = []
    for n in NUMBER.findall(str(text)):
        try:
            out.append(float(n.replace(",", "")))
        except ValueError:
            pass
    return out


def _close(a: float, b: float) -> bool:
    """Equal, or equal after normal rounding (e.g. 6,600.47 vs 6,600 or 9.12 vs 9.1).
    Small numbers get a small tolerance, so a made-up rate such as 0.0325 is
    not 'close' to a record id of 1."""
    return abs(a - b) <= max(abs(b) * 0.01, 0.5 if abs(b) >= 10 else 0.01)


class Reflector:
    def __init__(self, max_answer_revisions=2):
        self.max_answer_revisions = max_answer_revisions

    # ------------------------------------------------------------ before acting

    def check_tool_call(self, call: dict, user_text: str, session_records: list,
                        grounding_text: str = "", earlier_in_step=(), turn_results=()):
        """Review one planned tool call.

        session_records: records the agent saved earlier in this conversation (newest last).
        grounding_text: user messages + tool results so far (values the call may use).
        earlier_in_step: names of the tools planned before this one in the same decision.
        turn_results: (tool name, result) pairs that already ran this turn.
        """
        name, args = call["name"], call.get("arguments") or {}
        amount = args.get("amount")
        try:
            amount = float(str(amount).replace(",", ""))
        except (TypeError, ValueError):
            amount = None  # missing or not a number: the tool itself reports it

        # (g) A value that depends on another tool's result must wait for that result.
        if name == "convert_currency" and amount is not None:
            known_before = any(_close(n, amount) for n in numbers_in(grounding_text))
            if "query_expenses" in earlier_in_step and not known_before:
                total = last_query_total(turn_results)
                if total:
                    amt, cur = total
                    return (f"Reflection: amount {amount:.10g} is a guess. The total is "
                            f"{amt:.10g} {cur}. Call convert_currency with amount {amt:.10g}.")
                return ("Reflection: convert_currency needs the total from query_expenses, but "
                        f"both were planned in the same step, so the amount {amount:.10g} is a "
                        "guess. Call query_expenses first, then convert_currency with its total.")
            if not any(_close(n, amount) for n in numbers_in(grounding_text)):
                return (f"Reflection: the amount {amount:.10g} does not appear in the user's "
                        "messages or in any tool result, so it is a guess. If the user "
                        "asks to convert their spending, call query_expenses first and use "
                        "its total; otherwise ask the user for the amount.")
            return None

        # (a') A new amount in a correction must come from the user too.
        if name == "update_expense" and amount is not None and amount > 0:
            if not any(_close(n, amount) for n in numbers_in(user_text)):
                return (f"Reflection: the new amount {amount:.10g} does not appear in the "
                        f"user's message \"{user_text}\". Do not guess amounts: ask the "
                        "user what the correct amount is.")
            return None

        if name != "add_expense" or amount is None:
            return None

        # (a) The amount must come from the user, not from the model.
        if amount > 0 and not any(_close(n, amount) for n in numbers_in(user_text)):
            return (f"Reflection: the amount {amount:.10g} does not appear in the user's "
                    f"message \"{user_text}\". Do not guess amounts. If the user did "
                    "not say how much it cost, do not save anything: ask them how much it was.")

        # (b) A correction of a record saved earlier must update it, not add a new one.
        text = user_text.lower()
        if session_records and any(cue in text for cue in CORRECTION_CUES):
            last = session_records[-1]
            return (f"Reflection: the user seems to be correcting an earlier record, "
                    f"id {last['id']} ({last['note']} {last['amount']} {last['currency']}, "
                    f"{last['date']}). Adding a new record would leave the wrong one in place. "
                    f"Call update_expense with record_id {last['id']} instead, "
                    "unless this is really a new, different expense.")
        return None

    # ------------------------------------------------------------ before answering

    def check_answer(self, draft: str, turn_results: list, grounding_text: str):
        """Review the draft final answer.

        turn_results: list of (tool_name, result_dict) from this turn.
        grounding_text: user messages + tool results the answer may quote numbers from.
        """
        problems = []

        # (c) Never ask the user for an id the agent can look up.
        if ASKS_FOR_ID.search(draft):
            problems.append(
                "Do not ask the user for a record id. Call query_expenses with a "
                "keyword from the user's message (e.g. the item name) to find the id yourself.")

        # (d) Do not claim a write that did not happen.
        done = {name for name, res in turn_results if res.get("ok")}
        for pattern, tool in CLAIMS:
            word = pattern.search(draft)
            if word and tool not in done:
                problems.append(
                    f"Your answer says \"{word.group(0).strip()}\" but {tool} did not succeed in "
                    "this turn. Either call the right tool now or tell the user what really happened.")
                break

        # (f) Do not stop after announcing an action: do it.
        for pattern, tool in PROMISES:
            word = pattern.search(draft)
            if word and tool not in done:
                problems.append(
                    f"Your answer says \"{word.group(0).strip()}\" but you have not called "
                    f"{tool}. Call {tool} now (you have the record id from query_expenses), "
                    "then report the result.")
                break

        # (e) Every number in the answer must come from the user or a tool result.
        #     Small whole numbers ("3 expenses") are skipped; decimals (rates,
        #     converted amounts such as 9.1 USD) are always checked.
        known = numbers_in(grounding_text)
        invented = [n for n in numbers_in(draft)
                    if (n >= 10 or n != int(n)) and not any(_close(n, k) for k in known)]
        if invented:
            shown = ", ".join(f"{n:.10g}" for n in invented[:3])
            hint = ("Use query_expenses or convert_currency to get exact numbers, "
                    "and never compute them yourself.")
            total = last_query_total(turn_results)
            if total and "convert_currency" not in done:
                amt, cur = total
                hint = (f"If the user asked for another currency, call convert_currency with "
                        f"amount {amt:.10g} and from_currency {cur}, and quote its 'converted' "
                        "value. Never compute numbers yourself.")
            problems.append(
                f"The number(s) {shown} in your answer do not come from the user or any tool "
                f"result. {hint}")

        if not problems:
            return None
        return "Reflection on your draft answer: " + " ".join(problems) + \
            " Revise: call a tool if needed, then write the corrected answer."


UNSAFE_MARKERS = ("do not come from the user", "did not succeed", "you have not called")


def is_unsafe(critique: str) -> bool:
    """A draft with invented numbers or false claims must never reach the user."""
    return any(m in critique for m in UNSAFE_MARKERS)


def last_query_total(results):
    """(amount, currency) of the newest successful query_expenses with one currency."""
    for name, r in reversed(list(results)):
        if name == "query_expenses" and r.get("ok"):
            totals = r.get("totals") or {}
            if len(totals) == 1:
                cur, amt = next(iter(totals.items()))
                return float(amt), cur
            return None
    return None


def records_from(results) -> list:
    """Records saved by add_expense in a list of (tool_name, result) pairs."""
    return [r["record"] for name, r in results
            if name == "add_expense" and r.get("ok") and "record" in r]


def result_text(results) -> str:
    return " ".join(json.dumps(r, ensure_ascii=False) for _, r in results)
