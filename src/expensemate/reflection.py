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

from .config import CURRENCY_ALIASES

# Words that mean "the previous record was wrong" (English and Chinese).
CORRECTION_CUES = [
    "sorry", "actually", "it was", "wrong", "mistake", "correct",
    "should be", "change", "instead", "fix",
    "其實", "不是", "改", "錯", "應該是",
]

# Words that mean "remove a record" (HW4, check h).
DELETE_CUES = ["delete", "remove", "刪", "删", "去掉"]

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

# Amounts written in words (HW4): "午餐一百", "兩百五十", "fifty", "one hundred twenty".
_ZH_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_ZH_UNITS = {"十": 10, "百": 100, "千": 1000}
ZH_NUMBER = re.compile("[零〇一二兩两三四五六七八九十百千萬万]+")

_EN_SMALL = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_EN_TENS = {w: 10 * (i + 2) for i, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split())}
_EN_WORD = "|".join(list(_EN_SMALL) + list(_EN_TENS) + ["hundred", "thousand"])
EN_NUMBER = re.compile(rf"\b(?:a\s+)?(?:{_EN_WORD})(?:(?:\s+and\s+|[\s-]+)(?:{_EN_WORD}))*\b", re.I)

# Word numbers below this are ignored: "一本書" / "a book" / "two coffees" count
# items, not prices, and must not make a guessed amount look grounded.
MIN_WORD_AMOUNT = 10


def _zh_value(s: str):
    total = section = num = 0
    for ch in s:
        if ch in _ZH_DIGITS:
            num = _ZH_DIGITS[ch]
        elif ch in _ZH_UNITS:
            section += (num or 1) * _ZH_UNITS[ch]
            num = 0
        else:  # 萬 / 万
            total += (section + num or 1) * 10000
            section = num = 0
    return total + section + num


def _en_value(s: str):
    total = current = 0
    for w in re.split(r"[\s-]+", s.lower()):
        if w in ("and",):
            continue
        if w == "a":
            current = 1
        elif w in _EN_SMALL:
            current += _EN_SMALL[w]
        elif w in _EN_TENS:
            current += _EN_TENS[w]
        elif w == "hundred":
            current = (current or 1) * 100
        elif w == "thousand":
            total += (current or 1) * 1000
            current = 0
    return total + current


def word_numbers_in(text) -> list:
    """Amounts written in Chinese numerals or English words (values >= 10 only)."""
    text = str(text)
    vals = [_zh_value(m) for m in ZH_NUMBER.findall(text)]
    vals += [_en_value(m) for m in EN_NUMBER.findall(text)]
    return [float(v) for v in vals if v >= MIN_WORD_AMOUNT]


def numbers_in(text, words=False) -> list:
    """Numbers written with digits; with words=True also amounts written in words.
    Words are read only from the user's messages and tool results, never from the
    model's draft (a Chinese reply such as "十分抱歉" is not a number)."""
    out = []
    for n in NUMBER.findall(str(text)):
        try:
            out.append(float(n.replace(",", "")))
        except ValueError:
            pass
    if words:
        out += word_numbers_in(text)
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
            known_before = any(_close(n, amount) for n in numbers_in(grounding_text, words=True))
            if "query_expenses" in earlier_in_step and not known_before:
                total = last_query_total(turn_results)
                if total:
                    amt, cur = total
                    return (f"Reflection: amount {amount:.10g} is a guess. The total is "
                            f"{amt:.10g} {cur}. Call convert_currency with amount {amt:.10g}.")
                return ("Reflection: convert_currency needs the total from query_expenses, but "
                        f"both were planned in the same step, so the amount {amount:.10g} is a "
                        "guess. Call query_expenses first, then convert_currency with its total.")
            if not any(_close(n, amount) for n in numbers_in(grounding_text, words=True)):
                return (f"Reflection: the amount {amount:.10g} does not appear in the user's "
                        "messages or in any tool result, so it is a guess. If the user "
                        "asks to convert their spending, call query_expenses first and use "
                        "its total; otherwise ask the user for the amount.")
            return None

        # (a') A new amount in a correction must come from the user too.
        if name == "update_expense" and amount is not None and amount > 0:
            if not any(_close(n, amount) for n in numbers_in(user_text, words=True)):
                return (f"Reflection: the new amount {amount:.10g} does not appear in the "
                        f"user's message \"{user_text}\". Do not guess amounts: ask the "
                        "user what the correct amount is.")
            return None

        if name != "add_expense" or amount is None:
            return None

        # (a) The amount must come from the user, not from the model.
        if amount > 0 and not any(_close(n, amount) for n in numbers_in(user_text, words=True)):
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

    def repair_tool_call(self, call: dict, turn_results):
        """(g') HW4: a convert_currency amount that is a guess, when the real total is
        already known this turn, is replaced by that total instead of only being sent
        back as a critique. There is exactly one correct value, and the 7B model
        sometimes ignored the critique and wrote a made-up conversion (eval case 08).
        Returns the repaired call, or None when no safe repair exists."""
        if call["name"] != "convert_currency":
            return None
        total = last_query_total(turn_results)
        if not total:
            return None
        amt, cur = total
        args = dict(call.get("arguments") or {})
        src = str(args.get("from_currency") or "").strip().upper()
        if CURRENCY_ALIASES.get(src, src) != cur:
            return None
        args["amount"] = amt
        return {"name": call["name"], "arguments": args}

    # ------------------------------------------------------------ before answering

    def check_answer(self, draft: str, turn_results: list, grounding_text: str,
                     user_text: str = "", session_records=()):
        """Review the draft final answer.

        turn_results: list of (tool_name, result_dict) from this turn.
        grounding_text: user messages + tool results the answer may quote numbers from.
        user_text / session_records: the user's message and the records saved this
        session, used by check (h).
        """
        problems = []

        # (h) HW4: a correction that already gives the new amount must be done, not
        #     answered with a question ("Can you confirm the date?"). Eval case 16.
        writes = {"add_expense", "update_expense", "delete_expense"}
        wrote = any(name in writes and res.get("ok") for name, res in turn_results)
        text = user_text.lower()
        #     Same rule for a delete whose target is certain: the user asked to delete
        #     and the lookup this turn found exactly one record. Eval cases 10, 18.
        if "?" in draft and not wrote and any(cue in text for cue in DELETE_CUES):
            found = (last_query(turn_results) or {}).get("records") or []
            # The record the user means: the only one found, or the only one whose
            # note is named in the message ("Remove the MRT expense" -> note "MRT").
            named = [r for r in found if r.get("note") and r["note"].lower() in text]
            match = found if len(found) == 1 else named
            if len(match) == 1:
                rec = match[0]
                problems.append(
                    f"The user asked to delete it and exactly one record matches: id "
                    f"{rec['id']} ({rec['note']} {rec['amount']} {rec['currency']}, "
                    f"{rec['date']}). Do not ask for confirmation: call delete_expense with "
                    f"record_id {rec['id']}, then confirm what was deleted.")
        if "?" in draft and session_records and not wrote:
            if any(cue in text for cue in CORRECTION_CUES):
                named = [r for r in session_records
                         if r.get("note") and r["note"].lower() in text]
                target = (named or list(session_records))[-1]
                new = [n for n in numbers_in(user_text, words=True)
                       if n > 0 and not _close(n, float(target["amount"]))]
                if new:
                    problems.append(
                        f"The user is correcting record id {target['id']} ({target['note']} "
                        f"{target['amount']} {target['currency']}, {target['date']}) and already "
                        f"gave the new amount {new[-1]:.10g}. Do not ask a question: call "
                        f"update_expense with record_id {target['id']} and amount "
                        f"{new[-1]:.10g}, then confirm the change.")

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
        known = numbers_in(grounding_text, words=True)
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


def last_query(results):
    """Result of the newest successful query_expenses, or None."""
    for name, r in reversed(list(results)):
        if name == "query_expenses" and r.get("ok"):
            return r
    return None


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
