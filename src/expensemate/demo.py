"""Scripted demo: plays a fixed conversation against the real model.

Usage:  python run.py --demo [--trace]
        podman run --rm expensemate --demo --trace

It uses a fresh in-memory database, so your saved expenses are not touched.
The conversation shows all five tools, a correction, a currency conversion,
a delete, and one case where the agent must ask (the amount is missing).
"""
from . import db
from .agent import ExpenseAgent, OllamaLLM, format_trace
from .tools import Toolbox

DEMO_TURNS = [
    ("Log several expenses in one message", "lunch 120, MRT 30, coffee 65"),
    ("Correct a saved amount (act, don't ask)", "actually the coffee was 55"),
    ("Ask for a total", "how much did I spend today?"),
    ("Convert the total (query, then convert)", "how much is that in USD?"),
    ("Delete a record named by the user", "delete the MRT record"),
    ("Amount missing: the agent must ask", "taxi"),
    ("Answer the question", "250"),
    ("Final total by category", "show today's spending by category"),
]


def run_demo(show_trace: bool = False, llm=None) -> None:
    conn = db.connect(":memory:")
    agent = ExpenseAgent(llm or OllamaLLM(), Toolbox(conn))
    print("ExpenseMate demo (fresh in-memory database; your data is not touched)\n")

    for i, (title, text) in enumerate(DEMO_TURNS, 1):
        print(f"--- {i}. {title} ---")
        print(f"you> {text}")
        reply = agent.handle(text)
        if show_trace:
            print(format_trace(agent.last_trace, agent.last_stats))
        print(f"ExpenseMate> {reply}\n")

    print("--- Records in the database at the end ---")
    for r in map(db.row_to_record, db.search(conn)):
        print(f"  id {r['id']}: {r['date']}  {r['amount']:>8} {r['currency']}  "
              f"{r['category']:<14} {r['note']}")
