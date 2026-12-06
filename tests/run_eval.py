"""Run the agent with the REAL model on tests/eval_cases.json and score each case.

Usage:  python tests/run_eval.py [--cases tests/eval_cases.json] [--only 01,08]
                                 [--reflection on|off] [--repeat 3]

--reflection off runs the HW2 agent (no self-reflection), on runs the HW3 agent.
--repeat runs every case several times, because the model's answers vary.

Each case starts with a fresh in-memory database (plus optional seed records).
Dates in the cases are day offsets from today (0 = today, -1 = yesterday).
Results are printed as a table and saved to tests/results/.
"""
import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from expensemate import config, db  # noqa: E402
from expensemate.agent import ExpenseAgent, OllamaLLM, format_trace  # noqa: E402
from expensemate.tools import Toolbox  # noqa: E402


def day(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


def numbers_in(text: str):
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def check(expect, records, reply, tools_called, convert_amounts=()):
    """Return a list of failure reasons (empty list = pass)."""
    fails = []
    if "records" in expect:
        want = sorted((r["amount"], r["currency"], r["category"], day(r["date"]))
                      for r in expect["records"])
        got = sorted((r["amount"], r["currency"], r["category"], r["date"]) for r in records)
        if want != got:
            fails.append(f"records: expected {want}, got {got}")
    if "record_count" in expect and len(records) != expect["record_count"]:
        fails.append(f"record_count: expected {expect['record_count']}, got {len(records)}")
    for n in expect.get("reply_numbers", []):
        if float(n) not in numbers_in(reply):
            fails.append(f"reply is missing the number {n}")
    for t in expect.get("tools_called", []):
        if t not in tools_called:
            fails.append(f"tool {t} was not called")
    for t in expect.get("tools_not_called", []):
        if t in tools_called:
            fails.append(f"tool {t} should not be called")
    if "convert_amounts" in expect:
        # Every conversion that ran must use the real total (no guessed placeholder).
        want = sorted(float(a) for a in expect["convert_amounts"])
        got = sorted(set(convert_amounts))
        if got != want:
            fails.append(f"convert_currency amounts: expected {want}, got {got}")
    if expect.get("reply_has_question") and "?" not in reply:
        fails.append("reply does not ask a question")
    words = expect.get("reply_contains_any")
    if words and not any(w.lower() in reply.lower() for w in words):
        fails.append(f"reply contains none of {words}")
    return fails


def run_case(case, llm, reflection=True):
    conn = db.connect(":memory:")
    tb = Toolbox(conn)
    for s in case.get("seed", []):
        db.insert(conn, db.to_cents(s["amount"]), s.get("currency", "TWD"),
                  s["category"], day(s["date"]), s.get("note", ""))
    agent = ExpenseAgent(llm, tb, reflection=reflection)

    traces, replies, tools_called, convert_amounts = [], [], [], []
    stats = {"latency_s": 0.0, "llm_calls": 0, "tool_calls": 0, "tool_errors": 0,
             "reflections": 0}
    for turn in case["turns"]:
        reply = agent.handle(turn)
        replies.append(reply)
        traces.append(format_trace(agent.last_trace, agent.last_stats))
        # Count only tools that really ran (not calls stopped by self-reflection).
        tools_called += [s.data["name"] for s in agent.last_trace if s.kind == "observation"
                         and s.data["result"].get("blocked_by") != "self-reflection"]
        convert_amounts += [s.data["result"]["amount"] for s in agent.last_trace
                            if s.kind == "observation" and s.data["name"] == "convert_currency"
                            and s.data["result"].get("ok")]
        for k in stats:
            stats[k] += agent.last_stats.get(k, 0)

    records = tb.run("query_expenses", {})["records"]
    fails = check(case["expect"], records, replies[-1] or "", tools_called, convert_amounts)
    return {"id": case["id"], "type": case["type"], "input": " / ".join(case["turns"]),
            "reply": replies[-1], "passed": not fails, "fails": fails,
            "stats": {k: round(v, 2) for k, v in stats.items()}, "trace": "\n\n".join(traces)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=os.path.join(HERE, "eval_cases.json"))
    ap.add_argument("--only", help="comma-separated case ids")
    ap.add_argument("--reflection", choices=["on", "off"], default="on")
    ap.add_argument("--repeat", type=int, default=1)
    args = ap.parse_args()
    reflection = args.reflection == "on"

    with open(args.cases, encoding="utf-8") as f:
        cases = json.load(f)
    if args.only:
        keep = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in keep]

    llm = OllamaLLM()
    results = []
    for rep in range(1, args.repeat + 1):
        for case in cases:
            r = run_case(case, llm, reflection)
            r["run"] = rep
            results.append(r)
            mark = "PASS" if r["passed"] else "FAIL"
            print(f"run {rep} {r['id']} {mark:4} {r['type']:<28} {r['stats']['latency_s']:>6.1f}s  "
                  f"{'; '.join(r['fails'])}", flush=True)

    n = len(results)
    per_case = {}
    for r in results:
        per_case.setdefault(r["id"], []).append(r["passed"])
    summary = {
        "model": config.OLLAMA_MODEL, "date": datetime.now().isoformat(timespec="seconds"),
        "reflection": args.reflection, "repeat": args.repeat,
        "cases": len(cases), "runs": n, "passed": sum(r["passed"] for r in results),
        "success_rate": round(sum(r["passed"] for r in results) / n, 3) if n else 0,
        "cases_always_passed": sum(all(v) for v in per_case.values()),
        "avg_latency_s": round(sum(r["stats"]["latency_s"] for r in results) / n, 2) if n else 0,
        "avg_llm_calls": round(sum(r["stats"]["llm_calls"] for r in results) / n, 2) if n else 0,
        "tool_calls": sum(r["stats"]["tool_calls"] for r in results),
        "tool_errors": sum(r["stats"]["tool_errors"] for r in results),
        "tool_success_rate": round(1 - sum(r["stats"]["tool_errors"] for r in results) /
                                   max(1, sum(r["stats"]["tool_calls"] for r in results)), 3),
        "reflections": sum(r["stats"]["reflections"] for r in results),
        "per_case_pass": {k: f"{sum(v)}/{len(v)}" for k, v in per_case.items()},
    }
    print("\n" + json.dumps(summary, indent=2))

    out_dir = os.path.join(HERE, "results")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"eval-{datetime.now():%Y%m%d-%H%M%S}-reflection-{args.reflection}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "results": results}, f, ensure_ascii=False, indent=2)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
