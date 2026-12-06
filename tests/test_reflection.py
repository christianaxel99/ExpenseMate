"""Tests for the HW3 self-reflection checks, with a scripted fake LLM.

Each test replays one failure seen with the real model in HW2 and checks that
the critique reaches the model and the revised plan is the one that runs.
"""
from expensemate.agent import ExpenseAgent, LLMReply
from expensemate.reflection import Reflector

from test_agent import TODAY, ScriptedLLM, call, make_agent


def seen_text(llm, i):
    return " ".join(str(m.get("content")) for m in llm.seen[i])


def test_invented_amount_is_blocked_and_agent_asks():
    # HW2 eval case 12: "I bought a book" -> model saved 500 TWD it made up.
    agent, llm, tb = make_agent([
        LLMReply("", [call("add_expense", amount=500, category="Education", note="book")]),
        LLMReply("How much did the book cost?", []),
    ])
    reply = agent.handle("I bought a book")
    assert reply == "How much did the book cost?"
    assert tb.run("query_expenses", {})["count"] == 0
    assert "does not appear in the user's message" in seen_text(llm, 1)
    assert agent.last_stats["reflections"] == 1 and agent.last_stats["tool_calls"] == 0


def test_correction_becomes_update():
    # HW2 eval case 11: "sorry, it was 130" -> model added a second record.
    agent, llm, tb = make_agent([
        LLMReply("", [call("add_expense", amount=150, category="Food", note="lunch")]),
        LLMReply("Saved lunch 150 TWD.", []),
        LLMReply("", [call("add_expense", amount=130, category="Food", note="lunch")]),
        LLMReply("", [call("update_expense", record_id=1, amount=130)]),
        LLMReply("I've updated lunch to 130 TWD.", []),
    ])
    agent.handle("lunch 150")
    agent.handle("sorry, it was 130")
    q = tb.run("query_expenses", {})
    assert q["count"] == 1 and q["totals"] == {"TWD": 130}
    assert "update_expense with record_id 1" in seen_text(llm, 3)


def test_correction_critique_can_be_overruled():
    # If the model plans the same add again, it is treated as a real new expense.
    add = call("add_expense", amount=60, category="Food", note="snack")
    agent, llm, tb = make_agent([
        LLMReply("", [call("add_expense", amount=150, category="Food", note="lunch")]),
        LLMReply("Saved lunch 150 TWD.", []),
        LLMReply("", [add]),
        LLMReply("", [add]),
        LLMReply("I've saved snack 60 TWD.", []),
    ])
    agent.handle("lunch 150")
    agent.handle("actually I also had a snack 60")
    assert tb.run("query_expenses", {})["count"] == 2


def test_asking_for_id_is_revised_into_a_lookup():
    # HW2 eval cases 09/10: model asked the user for the record id.
    agent, llm, tb = make_agent([
        LLMReply("Could you please provide the ID of the coffee record?", []),
        LLMReply("", [call("query_expenses", keyword="coffee")]),
        LLMReply("", [call("delete_expense", record_id=1)]),
        LLMReply("I've deleted coffee 80 TWD.", []),
    ])
    tb.run("add_expense", {"amount": 80, "category": "Food", "note": "coffee"})
    reply = agent.handle("Delete the coffee record")
    assert reply == "I've deleted coffee 80 TWD."
    assert tb.run("query_expenses", {})["count"] == 0
    assert "Do not ask the user for a record id" in seen_text(llm, 1)


def test_false_claim_of_update_is_caught():
    agent, llm, _ = make_agent([
        LLMReply("I've corrected your lunch to 130 TWD.", []),
        LLMReply("Which lunch record should I change?", []),
    ])
    reply = agent.handle("lunch was 130")
    assert reply == "Which lunch record should I change?"
    assert "update_expense did not succeed" in seen_text(llm, 1)


def test_invented_total_is_caught():
    agent, llm, _ = make_agent([
        LLMReply("You spent about 450 TWD this week.", []),
        LLMReply("", [call("query_expenses", period="this_week")]),
        LLMReply("You spent 0 TWD this week.", []),
    ])
    agent.handle("how much this week?")
    assert "450" in seen_text(llm, 1) and "do not come from the user" in seen_text(llm, 1)


def test_answer_revisions_are_limited():
    bad = [LLMReply("Please give me the ID?", []) for _ in range(5)]
    agent, llm, _ = make_agent(bad)
    reply = agent.handle("delete coffee")
    assert reply == "Please give me the ID?"          # harmless: accepted after 2 revisions
    assert agent.last_stats["llm_calls"] == 3 and agent.last_stats["reflections"] == 2


def test_invented_number_is_never_sent_after_revisions():
    # Seen in HW3 run 3, case 08: "approximately 6,200,000 rupiah" kept after 2 revisions.
    bad = [LLMReply("That is approximately 6,200,000 rupiah.", []) for _ in range(5)]
    agent, llm, _ = make_agent(bad)
    reply = agent.handle("how much is my food in rupiah?")
    assert "6,200,000" not in reply and "could not work out a reliable answer" in reply
    assert agent.last_stats["llm_calls"] == 3


def test_good_steps_pass_without_critique():
    agent, llm, _ = make_agent([
        LLMReply("", [call("add_expense", amount=1200, category="Shopping", note="shoes")]),
        LLMReply(f"I've saved shoes 1,200 TWD (Shopping) on {TODAY}.", []),
    ])
    agent.handle("new shoes 1,200")
    assert agent.last_stats["reflections"] == 0 and agent.last_stats["llm_calls"] == 2


def test_reflection_off_keeps_hw2_behaviour():
    llm = ScriptedLLM([
        LLMReply("", [call("add_expense", amount=500, category="Education", note="book")]),
        LLMReply("Saved book 500 TWD.", []),
    ])
    _, _, tb = make_agent([])
    agent = ExpenseAgent(llm, tb, today_fn=lambda: TODAY, reflection=False)
    agent.handle("I bought a book")
    assert tb.run("query_expenses", {})["count"] == 1
    assert agent.last_stats["reflections"] == 0


def test_answer_check_ignores_non_claims_and_dates():
    r = Reflector()
    assert r.check_answer("You added coffee 80 TWD on 2026-11-19.", [],
                          "2026-11-19 coffee 80") is None


def test_announced_but_not_done_is_caught():
    # Seen in HW3 trial: "Let me update it to 55 TWD for you." with no update call.
    agent, llm, tb = make_agent([
        LLMReply("", [call("query_expenses", keyword="bubble tea")]),
        LLMReply("I found it. Let me update it to 55 TWD for you.", []),
        LLMReply("", [call("update_expense", record_id=1, amount=55)]),
        LLMReply("I've updated bubble tea to 55 TWD.", []),
    ])
    tb.run("add_expense", {"amount": 65, "category": "Food", "note": "bubble tea"})
    agent.handle("Change the bubble tea to 55")
    assert tb.run("query_expenses", {})["totals"] == {"TWD": 55}
    assert "you have not called update_expense" in seen_text(llm, 2)


def test_dependent_value_waits_for_the_other_tool():
    # Seen in HW2/HW3 runs: query + convert planned together, convert amount guessed (0 or 1).
    agent, llm, tb = make_agent([
        LLMReply("", [call("query_expenses", category="Food", period="today"),
                      call("convert_currency", amount=1, from_currency="TWD", to_currency="IDR")]),
        LLMReply("", [call("convert_currency", amount=200, from_currency="TWD", to_currency="IDR")]),
        LLMReply("You spent 200 TWD on food today, about 100,000 IDR.", []),
    ])
    tb.run("add_expense", {"amount": 200, "category": "Food", "note": "dinner"})
    reply = agent.handle("food today, and in rupiah?")
    assert "100,000 IDR" in reply
    # the total is already known, so the critique names the exact call to make
    assert "amount 1 is a guess. The total is 200 TWD" in seen_text(llm, 1)
    conv = [s for s in agent.last_trace if s.kind == "observation"
            and s.data["name"] == "convert_currency" and s.data["result"].get("ok")]
    assert len(conv) == 1 and conv[0].data["result"]["amount"] == 200.0


def test_convert_amount_must_be_grounded():
    agent, llm, tb = make_agent([
        LLMReply("", [call("convert_currency", amount=350, from_currency="TWD", to_currency="IDR")]),
        LLMReply("How much do you want to convert?", []),
    ])
    agent.handle("convert my spending to rupiah")
    assert "is a guess" in seen_text(llm, 1)
    assert agent.last_stats["tool_calls"] == 0


def test_convert_with_user_amount_passes():
    agent, llm, _ = make_agent([
        LLMReply("", [call("convert_currency", amount=15, from_currency="USD", to_currency="TWD")]),
        LLMReply("15 USD is 15 TWD at the test rate.", []),
    ])
    agent.handle("how much is 15 USD in TWD?")
    assert agent.last_stats["reflections"] == 0


def test_update_amount_must_come_from_user():
    agent, llm, tb = make_agent([
        LLMReply("", [call("update_expense", record_id=1, amount=50)]),
        LLMReply("What should the new amount be?", []),
    ])
    tb.run("add_expense", {"amount": 65, "category": "Food", "note": "bubble tea"})
    agent.handle("the bubble tea price was wrong")
    assert tb.run("query_expenses", {})["totals"] == {"TWD": 65}
    assert "new amount 50 does not appear" in seen_text(llm, 1)


def test_invented_rate_and_small_decimal_are_caught():
    # Seen in HW3 run 2, case 21: rate and USD amount made up without convert_currency.
    r = Reflector()
    grounding = ("Convert what I spent on transport this week into USD "
                 "{\"totals\": {\"TWD\": 280}, \"records\": [{\"id\": 1}, {\"id\": 9}]}")
    critique = r.check_answer("You spent 280 TWD. At 1 TWD = 0.0325 USD that is about 9.1 USD.",
                              [("query_expenses", {"ok": True})], grounding)
    assert critique and "0.0325" in critique and "9.1" in critique
