# HW3 – ExpenseMate: Agent Enhancement and Experiment (Self-Reflection)

<div class="meta"><span>Dec 6, 2026</span><span>@Axel</span><span>Student ID 411385061</span></div>

<div class="repo"><b>GitHub repository:</b> <a href="https://github.com/christianaxel99/ExpenseMate">https://github.com/christianaxel99/ExpenseMate</a><br>Code: <code>src/expensemate/reflection.py</code>, <code>src/expensemate/agent.py</code> · Test set: <code>tests/eval_cases.json</code> · Results: <code>tests/results/</code></div>

## 1. Original agent problem (HW2 agent)

The HW2 agent is a ReAct loop: the LLM (`qwen2.5:7b` on Ollama, temperature 0) picks a tool, the agent runs it, the result goes back to the LLM, and this repeats until the LLM answers. The tools are reliable and unit-tested, but the **model's decisions** were not. The HW2 feedback named the same problems:

> 記帳、查詢與匯率工具完整，測試如實揭露問題；實際模型仍會猜金額、把更正當新增，且相依工具數值可能臆測，應優先修正。

| Problem (feedback) | Real trace (HW2 agent) | Consequence |
|---|---|---|
| Guesses amounts (猜金額) | "I bought a book" → `add_expense(amount=500)` | invented record saved |
| Correction saved as new (把更正當新增) | "lunch 150", then "sorry, it was 130" → second record, reply "I've corrected…" | wrong total, false reply |
| Dependent values guessed (相依工具數值臆測) | query + convert planned in one step → `convert_currency(amount=0)` or `(amount=1)` before the total was known; or a made-up rate "1 TWD = 0.0325 USD → 9.1 USD" with no tool call | wrong conversion shown |
| Asks for what it can look up | "Delete the coffee record" → "Could you please provide the ID?" | task not done |

## 2. Problem

The agent **acts on its first idea without checking it**. Nothing compares a planned action with what the user said, a tool input with the results it depends on, or the final answer with what the tools actually returned. For an expense tracker this is the worst kind of error: a wrong record or number is produced silently and the reply says everything is fine.

## 3. Technical enhancement: self-reflection before acting and before answering

I added a self-reflection step (`reflection.py`). The agent reviews its own plan at two points. When a check fails, the critique goes back to the LLM, which revises (calls another tool, asks the user, or rewrites the answer).

```
LLM decision ─► [check planned tool call] ─ok─► run tool ─► observation ─► LLM ...
                      └─ problem: tool NOT run; critique returned as the observation
LLM draft answer ─► [check draft] ─ok─► final answer
                      └─ problem: critique added, LLM revises (max 2 times; a draft that
                         still invents numbers is replaced by an "I could not answer reliably" reply)
```

| Check | When | Rule | Feedback point |
|---|---|---|---|
| (a) Amount grounding | before `add_expense` / `update_expense` | the amount must appear in the user's message, else ask | 猜金額 |
| (b) Correction detection | before `add_expense` | correction words (sorry, actually, it was, 改, 不是…) after a record was saved this session → `update_expense` that id (the model may overrule by repeating the call) | 把更正當新增 |
| (g) Dependent values | before `convert_currency` | the amount must come from a result known **before** this step; if it was planned in the same step as `query_expenses`, it is blocked and the critique gives the real total | 相依工具數值臆測 |
| (e) Number grounding | draft answer | every number (decimals always; whole numbers ≥ 10) must appear in the user's messages or a tool result | 相依工具數值臆測 |
| (c) No id questions | draft answer | do not ask the user for a record id; look it up | – |
| (d), (f) No false claims | draft answer | "I've deleted / updated / saved" or "Let me update…" requires that tool to have succeeded this turn | 把更正當新增 |

**Design choices.** The checks are code, not a second LLM call: on a 7B local model, asking the same model to judge itself is slow and unreliable, while rules are fast, cost nothing when the step is fine, and give the same verdict every time. The LLM still does the revision. Loop control: at most 2 answer revisions per request, and blocked calls count toward the existing 5-step limit. `EXPENSEMATE_REFLECTION=off` runs exactly the HW2 behaviour, so before and after use the same code, model, prompt and tests.

Example after the change (case 08, real trace, shortened):

```
[Tool Call]    query_expenses({"date": "today", "category": "Food"})    -> totals {"TWD": 200}
[Tool Call]    convert_currency({"amount": 0, "from_currency": "TWD", "to_currency": "IDR"})
[Reflection]   amount 0 is a guess. The total is 200 TWD. Call convert_currency with amount 200.
[Tool Call]    convert_currency({"amount": 200, "from_currency": "TWD", "to_currency": "IDR"})
[Final Answer] You spent 200 TWD on food today. That is approximately 111,523 rupiah.
```

## 4. Experiment

**Test dataset** (`tests/eval_cases.json`): the 13 HW2 cases plus 8 new ones = **21 cases**. The new cases add a second example of each weak area (missing amount in English and Chinese, a second correction, change category, a second delete, a second query-then-convert) and two normal cases (comma amount, query yesterday) to check that nothing correct breaks. Each case starts with a fresh database and is scored automatically: saved records, numbers in the reply, tools called or not, and, for conversions, that every conversion that ran used the real total.

**Procedure.** The model's answers vary between runs, so every case ran **3 times** per condition (63 runs each): `python tests/run_eval.py --reflection off|on --repeat 3`.

| Metric | Before (HW2) | After (HW3) |
|---|---|---|
| **Success rate** (runs passed) | **33 / 63 = 52.4 %** | **60 / 63 = 95.2 %** |
| Cases passed in all 3 runs | 11 / 21 | 20 / 21 |
| Runs that saved a wrong or invented record (11, 12, 14, 15) | 12 | 0 |
| Runs that showed a made-up conversion (21) | 3 | 0 |
| Guessed `convert_currency` amounts sent to the tool | 6 (all `0`, stopped only by the tool's "> 0" check) | 0 (3 guesses blocked before running) |
| Tool success rate | 91.7 % (66/72) | 93.1 % (81/87) |
| Average latency per case | 4.0 s | 6.7 s |
| Average LLM calls per case | 2.0 | 2.9 |

| ID | Type | Before | After | ID | Type | Before | After |
|---|---|---|---|---|---|---|---|
| 01 | Single add | 3/3 | 3/3 | 12 | Missing amount | 0/3 | **3/3** |
| 02 | Multiple add | 3/3 | 3/3 | 13 | Off-topic | 3/3 | 3/3 |
| 03 | Add with date | 3/3 | 3/3 | 14 | Missing amount (2) | 0/3 | **3/3** |
| 04 | Add with currency | 3/3 | 3/3 | 15 | Missing amount (Chinese) | 0/3 | **3/3** |
| 05 | Chinese input | 3/3 | 3/3 | 16 | Follow-up correction (2) | 0/3 | 0/3 |
| 06 | Query by category | 3/3 | 3/3 | 17 | Change category | 0/3 | **3/3** |
| 07 | Query total | 3/3 | 3/3 | 18 | Delete (2) | 0/3 | **3/3** |
| 08 | Query + convert | 3/3 | 3/3 | 19 | Amount with comma | 3/3 | 3/3 |
| 09 | Correction | 0/3 | **3/3** | 20 | Query yesterday | 3/3 | 3/3 |
| 10 | Delete | 0/3 | **3/3** | 21 | Query + convert (2) | 0/3 | **3/3** |
| 11 | Follow-up correction | 0/3 | **3/3** | | | | |

## 5. Analysis

**Improvement.** Of the 10 cases that failed before, 9 now pass in every run, and the 11 that passed before still pass. All three feedback points are resolved on the test set: no guessed amount was saved, no correction was saved as a new record (case 11; edits in 09 and 17 also succeed), and no dependent value was guessed (cases 08, 21).

**Cost.** Reflection costs only when a check fires. Cases with no critique (01–07, 13, 19, 20) keep the same LLM calls and add about 0.4–1.0 s (case 01 was even faster; timings vary by run). Cases that needed fixing take 1–4 extra LLM calls (e.g. delete: 1.4 s → 12 s), acceptable because the fast answer before was wrong. The 6 remaining tool errors are in cases 10 and 18: told not to ask for the id, the model first guesses `record_id 1`, gets "not found", then searches and deletes the right record — the existing error handling recovers every time.

**Problems found while building it.** The experiment was run in rounds, and two rounds exposed faults in my own checks (results kept in `tests/results/`): (1) the number check ignored values below 10, so the made-up "9.1 USD" passed; decimals are now always checked, with a tighter tolerance for small numbers. (2) A first version of check (g) told the model to "call query_expenses first" even though the total was already known; the model re-queried, made up "6,200,000 rupiah", and after 2 revisions that draft was sent — case 08 went from 3/3 to 0/3. The fix was a short critique that states the real total, plus never sending a draft that still contains invented numbers.

**Remaining failure – case 16.** "taxi 250", then "actually the taxi was 200": the model replies "Can you confirm the date for the taxi expense?" and calls no tool. The checks review actions and claims; a cautious question is neither, so nothing fires. The record is not corrupted, but the task is not done.

**Limitations.** The checks are rules: amounts written in words ("午餐一百") are not recognised, so check (a) would block a correct save (safe, but annoying; not in the test set). Correction words are a fixed English/Chinese list. 21 cases × 3 runs is a small sample, written by me.

## 6. Conclusion

Self-reflection — rule-based checks of the agent's planned tool calls and draft answers, with the critique fed back to the LLM for revision — raised the success rate on 21 test cases from **52 % to 95 %**. Wrongly saved records dropped from 12 runs to 0, and wrong conversions from 3 to 0. The cost is about 2.7 s more latency and 0.9 more LLM calls per request, paid only when a check fires. Next steps for the final project: case 16 (correction answered with a question), word-number amounts, and the PEAS fix in the planning document.

**Reproduce:** `python -m pytest -q` (41 tests, no LLM needed) · `python tests/run_eval.py --reflection off --repeat 3` and `--reflection on --repeat 3` (needs Ollama + `qwen2.5:7b`). Final results: `eval-20261206-173202-reflection-off.json` (before) and `eval-20261206-180316-reflection-on.json` (after).
