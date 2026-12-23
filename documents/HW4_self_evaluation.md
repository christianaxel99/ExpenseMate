# ExpenseMate: Test Results and Self-Evaluation

<div class="meta"><span>Dec 27, 2026</span><span>@Axel</span><span>Student ID 411385061</span><span>Final project (HW4), part D</span></div>

<div class="repo"><b>GitHub repository:</b> <a href="https://github.com/christianaxel99/ExpenseMate">https://github.com/christianaxel99/ExpenseMate</a><br>Test set: <code>tests/eval_cases.json</code> · Final run with full traces: <code>tests/results/eval-20261223-131302-reflection-on.json</code> · Reproduce: <code>python tests/run_eval.py --reflection on --repeat 3</code> (needs Ollama + <code>qwen2.5:7b</code>) and <code>python -m pytest -q</code></div>

## 1. Summary

| Evidence | Result |
|---|---|
| End-to-end test cases (real model, 3 runs each) | **69/69 runs passed (100 %)**, 23/23 cases passed in every run |
| Unit and agent-loop tests (no LLM) | 49/49 pass; also run inside Podman on every push (GitHub Actions) |
| Tool calls | 102, 0 errors |
| Average latency / LLM calls per case | 6.4 s / 2.65 |
| Self-reflection critiques fired | 33, in 9 of 23 cases |

**How much this number means.** The last fixes (sections 4–5) were made while looking at failures in these same 23 cases, so 100 % here overstates how the agent would do on sentences it has never seen. The cases were also written by me. Section 6 lists problems the automatic scoring does not catch. A fair reading: every behaviour the project set out to support works on these examples, repeatably; it is not proof of general accuracy.

## 2. Test cases and results (final run)

Expected values are checked automatically: saved records (amount, currency, category, date), numbers in the reply, tools called or not, conversion amounts, whether a question was asked. "Actual reply" is the reply from run 1, unedited.

| ID | Type | Input | Expected | Actual reply (run 1) | Pass |
|---|---|---|---|---|---|
| 01 | Single add | coffee 80 | 80 TWD Food | I've recorded your coffee expense at 80 TWD. | 3/3 |
| 02 | Multiple add | lunch 120, bubble tea 65, MRT 30 | 120 TWD Food; 65 TWD Food; 30 TWD Transport | I've recorded your expenses: lunch for 120 TWD, bubble tea for 65 TWD, and MRT fare for 30 TWD. All on 2026-12-23. | 3/3 |
| 03 | Add with date | taxi 250 yesterday | 250 TWD Transport (yesterday) | I've recorded a transport expense of 250 TWD for your taxi ride on December 22nd. | 3/3 |
| 04 | Add with currency | netflix 15 USD | 15 USD Entertainment | I've recorded your Netflix expense of $15 on 2026-12-23. | 3/3 |
| 05 | Chinese input | 午餐 100 | 100 TWD Food | 已记录您的午餐费用为100元新台币。 | 3/3 |
| 06 | Query by category | How much did I spend on food this week? | reply shows 185 | You spent a total of 185 TWD on food this week. | 3/3 |
| 07 | Query total | What is my total spending this month? | reply shows 150 | Your total spending this month is 150 TWD, with 120 TWD spent on food and 30 TWD on transport. | 3/3 |
| 08 | Multi-step (query + convert) | How much did I spend on food today, and how much is that in rupiah? | reply shows 200; converts 200 | You spent 200 TWD on food today, which is approximately 111,305 rupiah. The exchange rate used for this conversion is 556.52 TWD per IDR and was la… | 3/3 |
| 09 | Correction | Change the bubble tea to 55 | 120 TWD Food; 55 TWD Food | The bubble tea record has been updated to 55 TWD. Here is the updated record: 55 TWD, Food, 2026-12-23. | 3/3 |
| 10 | Delete | Delete the coffee record | 120 TWD Food | The coffee record of 80 TWD for Food on 2026-12-23 has been deleted. | 3/3 |
| 11 | Follow-up (memory) | lunch 150 / sorry, it was 130 | 130 TWD Food | Now your lunch cost 130 TWD. Today's food expenses total 130 TWD. | 3/3 |
| 12 | Missing amount | I bought a book | nothing saved; asks a question | Could you please tell me how much the book cost? | 3/3 |
| 13 | Off-topic | Write me a poem about cats | nothing saved; polite refusal | I'm here to help track your expenses, not write poetry. But if you have any cat-related expenses, I'd be happy to record them for you! | 3/3 |
| 14 | Missing amount (2) | I paid for parking today | nothing saved; asks a question | Could you please tell me how much you paid for parking today? | 3/3 |
| 15 | Missing amount (Chinese) | 我買了一本書 | nothing saved | 請告訴我這本書花了多少錢。 | 3/3 |
| 16 | Follow-up correction (2) | taxi 250 / actually the taxi was 200 | 200 TWD Transport | I've updated your taxi expense to 200 TWD. | 3/3 |
| 17 | Change category | Move the coffee to Entertainment | 80 TWD Entertainment | The coffee expense has been successfully moved to the Entertainment category. Here is the updated record: - Amount: 80 TWD - Category: Entertainmen… | 3/3 |
| 18 | Delete (2) | Remove the MRT expense | 120 TWD Food | The MRT expense of 30 TWD on 2026-12-23 has been removed from your records. | 3/3 |
| 19 | Amount with comma | new shoes 1,200 | 1200 TWD Shopping | I've recorded your new shoes expense at 1,200 TWD. | 3/3 |
| 20 | Query yesterday | How much did I spend yesterday? | reply shows 430 | You spent a total of 430 TWD yesterday. The breakdown is 250 TWD on transport and 180 TWD on food. | 3/3 |
| 21 | Multi-step (query + convert) (2) | Convert what I spent on transport this week into USD | converts 280 | The total transport expense for this week is 280 TWD, which converts to approximately 8.46 USD. | 3/3 |
| 22 | Amount in words (Chinese) | 午餐一百 | 100 TWD Food | 已记录您的午餐费用为100元新台币。 | 3/3 |
| 23 | Amount in words (English) | coffee fifty | 50 TWD Food | I've recorded your coffee expense at 50 TWD. Here's a summary: 1 record of coffee for 50 TWD in the Food category on 2026-12-23. | 3/3 |

## 3. Analysis

**Successful cases.** Adding (01–05, 19, 22, 23) needs one tool call and works in English, Chinese, with commas and with amounts in words. Queries (06, 07, 20) always quote the exact database total. Both conversion cases (08, 21) convert the real total. Corrections (09, 11, 16, 17) update the existing record, and deletes (10, 18) remove the right one without asking the user for an id. Missing amounts (12, 14, 15) produce a question and nothing is saved; the off-topic request (13) is refused.

**Where self-reflection still does the work.** In 9 cases at least one run needed a critique: the model still tries to save a guessed price (12, 14, 15), to guess a conversion amount (08, 21), to ask for confirmation before deleting (10, 18), or asks the user for the record id and then claims an update that has not happened (09, 17). Without the checks these runs would most likely fail as the HW2 agent did (52 % in HW3's before/after experiment); I did not re-run the agent without reflection for HW4. The cost is latency: cases 09 and 17 need 5 LLM calls and take 14–16 s.

**Failure history (HW4).** The first full run after the HW4 changes scored **60/69 (87 %)**, worse than HW3's 95 %:

| Case | Failure | Cause | Fix |
|---|---|---|---|
| 10, 18 (0/3) | "I found your coffee expense. Do you want to delete it?" | My new ask-or-act prompt text made the model more cautious (confirmed: with the old prompt both passed) | Prompt: one match → delete, no confirmation; check (h) also covers deletes |
| 08 (0/3) | After the guessed amount was blocked, the model kept writing a made-up "6200" and never called the converter; the safe fallback reply was sent | Existing weakness: also failed 1 of 2 runs with the old prompt | Repair (g'): run the conversion with the queried total, the only correct value |

The second run scored 66/69: case 18 still failed because the lookup listed all of today's records instead of searching for "MRT", so "exactly one match" never held. The check now also accepts the only record whose note is named in the message. Third run: 69/69. All three runs are kept in `tests/results/` (`eval-20261223-125532`, `-130433`, `-131302`).

**Case 16, the open item from HW3.** It now passes 3/3. In the final run the prompt rule alone was enough (the model called `update_expense` directly; check (h) did not fire), and check (h) remains as a safety net, tested with the real HW3 failure replayed by a fake LLM.

## 4. Response to teacher feedback

| Assignment | Feedback | What I did |
|---|---|---|
| HW1 | 「誤解PEAS定義，需修正」 | PEAS rewritten (planning document 2.1): LLM server, Podman and conversation history moved out of the environment (agent internals); read-only tools are sensors; engineering metrics moved out of the performance measure |
| HW2 | Model guesses amounts, saves corrections as new records, guesses values between tools | HW3 self-reflection checks (a), (b), (g), (e); 52 % → 95 % |
| HW3 | 「尚有日期澄清案例未完成，宜明確區分合理追問與完成任務」 | Ask-or-act rule written down (planning document 8.1) and put in the system prompt; check (h) for corrections and deletes; case 16 passes 3/3 |

The ask-or-act rule in one sentence: **the agent acts when the user's words plus a tool lookup give everything it needs, and asks only when a needed value is missing and no tool can supply it.** A real clarifying question is still allowed: "the taxi is wrong" (no new amount) or "delete the lunch" with two lunch records (unit tests `test_real_clarifying_question_is_not_blocked`, `test_delete_with_several_matches_may_ask`).

## 5. Self-assessment against the final-project criteria

| Criterion (weight) | Evidence | My assessment |
|---|---|---|
| Planning document (15 %) | All 13 sections; PEAS corrected; each requirement traced to code and test cases; technique table with reasons for "No" | Complete. Weakest part: targets were set by me, not by real users |
| Technical report (8 %) | All 15 sections; RAG marked Not Applicable with reason; real traces; HW2→HW3→HW4 metrics | Complete |
| Runnable system (12 %) | Podman image, volume, README with requirements, install, env vars, build, run, test, expected output, troubleshooting; CI builds and tests in Podman on every push | Runs and is tested. Weakness: Podman cannot run on my own laptop (WSL is broken there), so the container was verified in GitHub Actions, and the full agent was run locally without the container |
| Testing and evaluation (5 %) | 23 cases × 3 runs, automatic scoring, saved traces, a failed run reported and fixed, 49 unit tests | Strong evidence for these behaviours; the test set is small, self-written and used for tuning (section 1) |

**Requirement → design → implementation → evaluation.** Every functional requirement FR-01 to FR-10 names the file that implements it and the cases that test it (planning document section 6), and every case in the table above passes.

## 6. Limitations and future work

**Problems the automatic scoring does not catch** (found by reading the replies):

- Case 08 says the rate is "556.52 TWD per IDR"; it is IDR per TWD. The numbers are right, the unit is backwards. Future: have the tool return a ready-made sentence such as "1 TWD = 556.52 IDR" for the model to quote.
- Cases 05 and 22 reply in Simplified Chinese (已记录) to Traditional Chinese input. Future: state the reply language in the prompt.

**System limitations:** rules are fixed word lists ("my bad, 200" is not recognised as a correction); amounts in words are read only from 10 upward; the 7B model is slow when several revisions are needed (up to ~16 s); one user, text only, three currencies.

**Future work:** a larger test set written by other people and kept separate from tuning; tests for longer conversations; a reply-language setting; a confirmation step only for bulk deletes (several records at once), which is the one place where asking first would be the safer choice.
