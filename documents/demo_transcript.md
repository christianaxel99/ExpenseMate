# ExpenseMate demo transcript

This is the real, unedited output of one demo run (2026-12-24, `qwen2.5:7b` on Ollama, temperature 0, reflection on).
Reproduce it with:

```
python run.py --demo --trace
# or, in the container:
podman run --rm expensemate --demo --trace
```

The demo uses a fresh in-memory database, so it never touches saved expenses. Because the model's wording varies, the replies will not be word-for-word the same on another run; the tool calls and the saved records should be.

What each turn shows:

| Turn | Shows |
|---|---|
| 1 | Several expenses in one message → three `add_expense` calls, categories chosen by the agent |
| 2 | A correction is done with `update_expense` without asking (the ask-or-act rule, HW4) |
| 3 | A total comes from `query_expenses`, not from the model's own arithmetic |
| 4 | A follow-up conversion uses the queried total in `convert_currency` (live rate) |
| 5 | A delete with one clear match is done without asking for confirmation |
| 6–7 | The amount is missing, so the agent asks one question, then saves the answer |
| 7 | Self-reflection: the draft mentioned a total (425) that no tool had returned, so the check made the agent call `query_expenses` first |
| 8 | A summary answered from the conversation; every number in it came from earlier tool results |

One known weakness is visible in turn 4: the model writes the rate as "TWD per USD" when it is USD per TWD. The converted amount itself (6.19 USD) is correct. This is listed under limitations in the self-evaluation.

## Output

```
ExpenseMate demo (fresh in-memory database; your data is not touched)

--- 1. Log several expenses in one message ---
you> lunch 120, MRT 30, coffee 65
[User Input]   lunch 120, MRT 30, coffee 65
[Decision 1]   call add_expense, add_expense, add_expense
[Tool Call]    add_expense({"amount": 120, "category": "Food", "note": "lunch"})
[Observation]  {"ok": true, "record": {"id": 1, "amount": 120, "currency": "TWD", "category": "Food", "date": "2026-12-24", "note": "lunch"}}
[Tool Call]    add_expense({"amount": 30, "category": "Transport", "note": "MRT"})
[Observation]  {"ok": true, "record": {"id": 2, "amount": 30, "currency": "TWD", "category": "Transport", "date": "2026-12-24", "note": "MRT"}}
[Tool Call]    add_expense({"amount": 65, "category": "Food", "note": "coffee"})
[Observation]  {"ok": true, "record": {"id": 3, "amount": 65, "currency": "TWD", "category": "Food", "date": "2026-12-24", "note": "coffee"}}
[Final Answer] I've recorded your expenses: lunch for 120 TWD, MRT fare for 30 TWD, and coffee for 65 TWD.
[Stats]        {"latency_s": 11.35, "llm_calls": 2, "tool_calls": 3, "tool_errors": 0, "reflections": 0}
ExpenseMate> I've recorded your expenses: lunch for 120 TWD, MRT fare for 30 TWD, and coffee for 65 TWD.

--- 2. Correct a saved amount (act, don't ask) ---
you> actually the coffee was 55
[User Input]   actually the coffee was 55
[Decision 1]   call update_expense
[Tool Call]    update_expense({"record_id": 3, "amount": 55})
[Observation]  {"ok": true, "record": {"id": 3, "amount": 55, "currency": "TWD", "category": "Food", "date": "2026-12-24", "note": "coffee"}}
[Final Answer] The coffee expense has been updated to 55 TWD.
[Stats]        {"latency_s": 2.78, "llm_calls": 2, "tool_calls": 1, "tool_errors": 0, "reflections": 0}
ExpenseMate> The coffee expense has been updated to 55 TWD.

--- 3. Ask for a total ---
you> how much did I spend today?
[User Input]   how much did I spend today?
[Decision 1]   call query_expenses
[Tool Call]    query_expenses({"date": "2026-12-24"})
[Observation]  {"ok": true, "filters": {"start_date": "2026-12-24", "end_date": "2026-12-24", "category": null, "keyword": null}, "count": 3, "totals": {"TWD": 205}, "by_category": {"Food": {"TWD": 175}, "Transport": {"TWD": 30}}, "records": [{"id": 1, "amount": 120, "currency": "TWD", "category": "Food", "date": "2026-12-24", "note": "lunch"}, {"id": 2, "amount": 30, "currency": "TWD", "category": "Transport", "date": "2026-12-24", "note": "MRT"}, {"id": 3, "amount": 55, "currency": "TWD", "category": "Food", "date": "2026-12-24", "note": "coffee"}], "records_shown": 3}
[Final Answer] Today, you spent a total of 205 TWD. You spent 175 TWD on food and 30 TWD on transportation.
[Stats]        {"latency_s": 4.35, "llm_calls": 2, "tool_calls": 1, "tool_errors": 0, "reflections": 0}
ExpenseMate> Today, you spent a total of 205 TWD. You spent 175 TWD on food and 30 TWD on transportation.

--- 4. Convert the total (query, then convert) ---
you> how much is that in USD?
[User Input]   how much is that in USD?
[Decision 1]   call convert_currency
[Tool Call]    convert_currency({"to_currency": "USD", "amount": 205, "from_currency": "TWD"})
[Observation]  {"ok": true, "amount": 205.0, "from_currency": "TWD", "converted": 6.19, "to_currency": "USD", "rate": 0.030213, "rate_source": "live", "rate_as_of": "2026-12-24T22:36:12"}
[Final Answer] Today's total expense of 205 TWD is approximately 6.19 USD. The exchange rate used for this conversion is 0.030213 TWD per USD.
[Stats]        {"latency_s": 7.32, "llm_calls": 2, "tool_calls": 1, "tool_errors": 0, "reflections": 0}
ExpenseMate> Today's total expense of 205 TWD is approximately 6.19 USD. The exchange rate used for this conversion is 0.030213 TWD per USD.

--- 5. Delete a record named by the user ---
you> delete the MRT record
[User Input]   delete the MRT record
[Decision 1]   call delete_expense
[Tool Call]    delete_expense({"record_id": 2})
[Observation]  {"ok": true, "deleted": {"id": 2, "amount": 30, "currency": "TWD", "category": "Transport", "date": "2026-12-24", "note": "MRT"}}
[Final Answer] The MRT record has been deleted. Your updated expenses for today total 175 TWD (all food expenses).
[Stats]        {"latency_s": 3.51, "llm_calls": 2, "tool_calls": 1, "tool_errors": 0, "reflections": 0}
ExpenseMate> The MRT record has been deleted. Your updated expenses for today total 175 TWD (all food expenses).

--- 6. Amount missing: the agent must ask ---
you> taxi
[User Input]   taxi
[Final Answer] Could you please specify the amount for the taxi expense?
[Stats]        {"latency_s": 0.94, "llm_calls": 1, "tool_calls": 0, "tool_errors": 0, "reflections": 0}
ExpenseMate> Could you please specify the amount for the taxi expense?

--- 7. Answer the question ---
you> 250
[User Input]   250
[Decision 1]   call add_expense
[Tool Call]    add_expense({"amount": 250, "category": "Transport", "note": "taxi"})
[Observation]  {"ok": true, "record": {"id": 4, "amount": 250, "currency": "TWD", "category": "Transport", "date": "2026-12-24", "note": "taxi"}}
[Reflection]   (answer) Reflection on your draft answer: The number(s) 425 in your answer do not come from the user or any tool result. Use query_expenses or convert_currency to get exact numbers, and never compute them yourself. Revise: call a tool if needed, then write the corrected answer.
[Decision 2]   call query_expenses — Let me update the total using the tool to get the exact amount.
[Tool Call]    query_expenses({"date": "2026-12-24"})
[Observation]  {"ok": true, "filters": {"start_date": "2026-12-24", "end_date": "2026-12-24", "category": null, "keyword": null}, "count": 3, "totals": {"TWD": 425}, "by_category": {"Food": {"TWD": 175}, "Transport": {"TWD": 250}}, "records": [{"id": 1, "amount": 120, "currency": "TWD", "category": "Food", "date": "2026-12-24", "note": "lunch"}, {"id": 3, "amount": 55, "currency": "TWD", "category": "Food", "date": "2026-12-24", "note": "coffee"}, {"id": 4, "amount": 250, "currency": "TWD", "category": "Transport", "date": "2026-12-24", "note": "taxi"}], "records_shown": 3}
[Final Answer] Today's total expenses are 425 TWD, with 175 TWD spent on food and 250 TWD on transportation.
[Stats]        {"latency_s": 10.96, "llm_calls": 4, "tool_calls": 2, "tool_errors": 0, "reflections": 1}
ExpenseMate> Today's total expenses are 425 TWD, with 175 TWD spent on food and 250 TWD on transportation.

--- 8. Final total by category ---
you> show today's spending by category
[User Input]   show today's spending by category
[Final Answer] Today's spending by category is as follows: 175 TWD on food and 250 TWD on transportation, totaling 425 TWD.
[Stats]        {"latency_s": 2.3, "llm_calls": 1, "tool_calls": 0, "tool_errors": 0, "reflections": 0}
ExpenseMate> Today's spending by category is as follows: 175 TWD on food and 250 TWD on transportation, totaling 425 TWD.

--- Records in the database at the end ---
  id 1: 2026-12-24       120 TWD  Food           lunch
  id 3: 2026-12-24        55 TWD  Food           coffee
  id 4: 2026-12-24       250 TWD  Transport      taxi
```
