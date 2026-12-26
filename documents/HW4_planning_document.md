# ExpenseMate: Project Planning Document (Final Version)

<div class="meta"><span>Dec 27, 2026</span><span>@Axel</span><span>Student ID 411385061</span><span>Final project (HW4), part A</span></div>

<div class="repo"><b>GitHub repository:</b> <a href="https://github.com/christianaxel99/ExpenseMate">https://github.com/christianaxel99/ExpenseMate</a><br>This is the HW1 planning document updated to match the finished system. The technical report (part B) explains <i>how</i> it is built; the self-evaluation report (part D) gives the test results.</div>

**What changed since HW1.** (1) The PEAS analysis (section 2.1) is rewritten after the HW1 feedback 「誤解PEAS定義，需修正」. (2) Planned items are now stated as built, with the file that implements them and the test cases that check them. (3) Self-reflection (HW3) and the "ask or act" rule (HW4, after the HW3 feedback) are added. (4) Targets are compared with measured results.

## 1. Project Overview

**Project name:** ExpenseMate, a natural-language personal expense tracker agent.

**Purpose:** The user records and queries expenses by typing ordinary sentences, such as "lunch 120, MRT 30" or "午餐一百". The agent turns each sentence into records in a local database, corrects or deletes records on request, converts currencies, and answers questions such as "How much did I spend on food this week, in rupiah?". All numbers come from tools, never from the language model.

**Background:** Students often track spending in spreadsheets or note apps, which need manual typing into fixed fields and cannot answer questions in plain language. International students also handle two currencies. An LLM can remove the formatting work, while a database and tools keep every number exact.

## 2. Problem Description

**What problem does it solve?**

- Manual entry is slow: each expense needs a date, amount, currency and category in separate fields, so many people stop recording.
- Existing tools give fixed reports, not answers to free questions such as "How much did I spend yesterday?".
- Students abroad spend in one currency but think in another, so totals are hard to judge.

**Why is it worth solving?**

- Knowing where money goes is the first step to budgeting, and quick entry makes the habit easier to keep.
- The task suits an agent: the LLM handles messy language, tools keep the numbers exact.
- Results are easy to verify: each saved amount and each total is either right or wrong. This makes honest testing possible, and it also means a wrong number saved silently is the worst failure, which shaped the design (section 9).

### 2.1 PEAS analysis (corrected)

The HW1 version put the agent's own parts (LLM server, Podman runtime, conversation history) into the Environment and Sensors, listed read-only tools as Actuators, and used engineering metrics as Performance measures. The corrected version keeps one rule: **the environment is what the agent observes and changes; the agent's own components are not part of it.**

**P: Performance measure** (how the user judges the result)

| Measure | Definition | Target | Measured (final) |
|---|---|---|---|
| Record accuracy | Saved records have the right amount, currency, category and date | ≥ 90 % | 100 % (42/42 runs with records) |
| Answer accuracy | Totals and conversions in replies equal the database and the tool result | 100 % | 100 % (15/15 query runs) |
| No false or invented output | No guessed amount saved, no correction saved as a new record, no claim of a change that did not happen | 0 cases | 0 |
| Clarification correctness | Asks when a needed value is missing; acts when it is given (section 8.1) | 100 % | 100 % (18/18: asked in 12, 14, 15; acted in 10, 16, 18) |
| Task success rate | Test runs fully passed | ≥ 85 % | 100 % (69/69) |
| Response time | Seconds the user waits per request | < 15 s | 6.4 s average; slowest case 15.5 s |

Tool success rate and LLM calls per request are **engineering metrics**: they explain cost and errors inside the agent but are not what the user values. They are reported in the evaluation (section 12), not here.

**E: Environment**

| Element | Description |
|---|---|
| User | One person typing expenses, corrections and questions in a command-line chat |
| Expense records | The user's saved expenses (SQLite file on a mounted volume); they persist between sessions |
| Exchange-rate service | External API giving current rates; may be unreachable |
| Calendar | The current date, needed for "today", "yesterday", "this week" |

Properties: **partially observable** (the agent sees all records but not what a vague message means), **stochastic** (user wording and exchange rates vary; the database itself is deterministic), **sequential** ("actually it was 130" refers to an earlier turn), **static** while the agent decides, **discrete** (messages, tool calls and records are distinct steps), **single agent**.

**A: Actuators** (actions that change the environment)

| Actuator | Effect |
|---|---|
| `add_expense` | Inserts a record |
| `update_expense` | Changes fields of a record |
| `delete_expense` | Removes a record |
| Reply to the user | Shows a confirmation, an answer or a clarifying question |

**S: Sensors** (how the agent perceives the environment)

| Sensor | What it perceives |
|---|---|
| User message | The typed text |
| `query_expenses` | Saved records and totals for a period, category or keyword (read-only) |
| `convert_currency` | The current exchange rate and whether it is live, cached or fallback (read-only) |
| Write-tool results | Confirmation or error after `add`/`update`/`delete` (e.g. "record not found") |
| System clock | Today's date |

**Not part of PEAS (the agent's own internals):** the LLM (`qwen2.5:7b` on Ollama), the agent loop, the self-reflection checks, the conversation history and the list of records saved this session (internal state), and the Podman container the agent runs in.

## 3. Target Users

| User group | Main needs |
|---|---|
| University students | Fast entry of small daily expenses; weekly and monthly totals |
| International students | Spending recorded in one currency (TWD) and viewed in another (IDR, USD); Chinese or English input |
| Young workers on a budget | Spending by category to see where to cut back |

All groups need entry in plain sentences, correct totals, and answers without building reports by hand.

## 4. User Scenario

**Rina, an international student in Taipei.**

1. After class she types "lunch 120, bubble tea 65, MRT 30". The agent saves three records (Food, Food, Transport; today; TWD) and lists them.
2. She types "午餐一百" for a second meal; the agent saves 100 TWD, Food.
3. She types "I bought a book". No price was given and no tool can know it, so the agent **asks** "How much did the book cost?" and saves nothing.
4. She types "taxi 250", then "actually the taxi was 200". The new amount is given and the record is known, so the agent **acts**: it updates the taxi record to 200 without asking anything.
5. On Sunday she asks "How much did I spend on food this week, and how much is that in rupiah?". The agent queries this week's Food total, then converts that exact total and answers with both numbers.

This covers adding, querying, converting and correcting, and both sides of the ask-or-act rule.

## 5. Project Goals

1. **Accurate records** from free text in English or Chinese, including amounts written in words.
2. **Exact answers:** all totals and conversions come from tools.
3. **No silent errors:** the agent never saves a guessed amount, never turns a correction into a new record, and never claims an action it did not take (self-reflection, HW3).
4. **Ask only when needed:** ask when a value is missing; otherwise finish the task (HW4).
5. **Reproducible deployment** in a Podman container, with the LLM served locally by Ollama.
6. **Measured quality** on a fixed test set, run several times.

## 6. Functional Requirements

| ID | Requirement | Priority | Implemented in | Checked by (eval cases / unit tests) |
|---|---|---|---|---|
| FR-01 | Extract one or more expenses (amount, currency, category, date, note) from a sentence, in English or Chinese, with digits or number words | Must | LLM + `add_expense` schema; `reflection.word_numbers_in` | 01–05, 19, 22, 23 |
| FR-02 | Save each expense with `add_expense` | Must | `tools.py`, `db.py` | 01–05; `test_tools.py` |
| FR-03 | Answer spending questions (by period, category, keyword) with `query_expenses` | Must | `tools.py` | 06, 07, 20 |
| FR-04 | Convert amounts (TWD, IDR, USD) with `convert_currency`, using the queried total | Must | `tools.py`; reflection check (g) | 08, 21 |
| FR-05 | Update or delete a record when asked, finding its id itself | Must | `update_expense`, `delete_expense`; checks (b), (c), (h) | 09–11, 16–18 |
| FR-06 | Ask a clarifying question when the amount or item is missing, instead of guessing | Must | prompt; check (a) | 12, 14, 15 |
| FR-07 | Use defaults (today, TWD, closest category) and show them in the confirmation | Must | prompt; tool defaults | 01, 02, 05 |
| FR-08 | Politely refuse requests unrelated to expenses | Could | prompt | 13 |
| FR-09 | Check planned writes and draft answers before acting (self-reflection) | Must | `reflection.py` | 08–12, 14–18, 21; `test_reflection.py` |
| FR-10 | Finish a task instead of asking when the needed values are given (section 8.1) | Must | prompt; check (h); repair (g') | 08, 10, 11, 16, 18; `test_reflection.py` |

## 7. Non-Functional Requirements

| Category | Requirement | Status |
|---|---|---|
| Response time | Under 15 s per request on a laptop running a 7B model | Met on average (6.4 s per test case); the slowest case, 17 (change category, 5 LLM calls), averaged 15.5 s, just over the target |
| Reliability | Amounts stored as integer cents; the LLM never does arithmetic; max 5 tool steps and max 2 answer revisions per request; a draft with invented numbers is never shown | Met; unit-tested |
| Security and privacy | Expenses stay in a local SQLite file; the LLM runs locally; only currency codes go to the exchange-rate API | Met |
| Deployment | Agent in a Podman container built from `Containerfile`; database on a volume; build and tests run in Podman on every push (GitHub Actions) | Met |
| Usability | Plain sentences in a CLI chat; every change is echoed back; `--trace` shows each step | Met |
| Maintainability | Each tool is a separate function with a schema, documented input/output and error handling; 50 unit tests run without an LLM | Met |

## 8. Agent Execution Requirements

| Item | Description |
|---|---|
| Agent purpose | Turn expense messages into correct records and answer spending questions with exact numbers |
| Input | One text message, e.g. "lunch 120, MRT 30", "午餐一百", "How much did I spend yesterday?" |
| Output | A short reply: confirmation of saved/changed records, an answer with totals, or one clarifying question; plus a full execution trace in `logs/` |
| Operating environment | Python 3.12 in a Podman container; Ollama with `qwen2.5:7b` on the host; SQLite file on a volume |
| External tools | `add_expense`, `query_expenses`, `update_expense`, `delete_expense` (SQLite); `convert_currency` (open.er-api.com, with cached and built-in fallback rates) |
| Memory | Long-term: the expense database. Short-term: the last 10 turns of conversation and the records saved this session, so "actually it was 130" finds the right record |
| Domain knowledge | Category list (Food, Transport, Shopping, Bills, Education, Entertainment, Health, Other); currencies TWD/NTD, IDR, USD; date words; correction words in English and Chinese |

### 8.1 When the agent asks and when it acts

Added for the final version, after the HW3 feedback 「宜明確區分合理追問與完成任務」.

| Situation | Agent does | Example |
|---|---|---|
| Everything needed is in the message, the conversation, or a tool lookup | **Act** | "actually the taxi was 200" → update the taxi record to 200 |
| The record id is needed | **Act**: look it up with `query_expenses` | "Delete the coffee record" |
| A field has a default (date, currency, category) | **Act** with the default and show it | "coffee 80" → today, TWD, Food |
| The amount of a new expense is missing | **Ask** | "I bought a book" → "How much was it?" |
| The user asks to delete and exactly one record matches | **Act**: delete it, no confirmation question; the deleted record is shown | "Delete the coffee record" |
| A correction gives no new value | **Ask** | "the taxi is wrong" → "What should it be?" |
| Several records match and nothing tells them apart | **Ask** which one | two "lunch" records today |

The rule is in the system prompt (`prompts.py`) and enforced by reflection check (h): if the user corrects a record saved this session and gives the new amount, or asks to delete and exactly one found record is the one meant (the only result, or the only one named in the message), a draft that only asks a question is sent back to the model with the record id (and amount) to use.

## 9. Agent Architecture

![ExpenseMate system architecture](architecture.svg)

ExpenseMate is a single tool-using agent with a ReAct loop and self-reflection. For each message: (1) the loop sends the system prompt, recent history and tool schemas to the LLM; (2) the LLM answers or plans tool calls; (3) each planned call is checked by the reflection rules and either runs or is sent back with a critique; (4) results go back to the LLM as observations; (5) steps 2–4 repeat (max 5 tool steps); (6) the draft answer is checked; a critique causes a revision (max 2); (7) the answer is shown and the trace saved.

## 10. Technology Selection

| Component | Choice | Reason |
|---|---|---|
| LLM | `qwen2.5:7b` (Q4_K_M) via Ollama, temperature 0 | Free, local (expenses stay private), native tool calling at 7B; used since HW2 |
| LLM server | Ollama on the host | Simple local serving; exempt from the container rule |
| Language / framework | Python 3.12, `ollama` client, no agent framework | A ~240-line hand-written loop is easy to debug, test and explain |
| Tools | Python functions over SQLite and an HTTP rate API | Exact storage and arithmetic |
| Memory | SQLite (long-term) + in-session history (short-term) | Expenses must persist; follow-ups need recent context |
| Container | Podman, `Containerfile`, volume `/data` | Required by the course; reproducible for the TA |
| CI | GitHub Actions running `podman build` + tests | Proof the container builds and tests pass on a clean machine |

**Agent technique selection**

| Technique | Used? | Reason |
|---|---|---|
| LLM | Yes | Understands free text and chooses tools |
| Memory | Yes | Database = long-term; chat history and session records = short-term, needed for follow-up corrections |
| Tool use | Yes | Storage, totals and conversions must be exact |
| ReAct | Yes | Some requests need several dependent steps (find the id, then update; query the total, then convert) |
| Self-Reflection | Yes (HW3, extended in HW4) | The HW2 agent guessed amounts and saved corrections as new records; rule-based checks raised success from 52 % to 95 % (HW3). Rules, not a second LLM call: faster and repeatable on a 7B model |
| Guardrails | Yes | Tool input validation, step and revision limits, off-topic refusal, never sending invented numbers |
| Planning (separate planner) | No | Requests need at most 2–3 steps; ReAct already plans one step at a time |
| RAG | No | No document collection; the category list fits in the prompt |
| Multi-Agent | No | One user, five tools: a single agent is enough, and more agents would add LLM calls on a slow local model |

## 11. Development Plan (completed)

| Phase | Deadline | Delivered |
|---|---|---|
| HW1 Planning | 2026-10-18 | Planning document; repository |
| HW2 Working prototype | 2026-11-22 | ReAct loop, all 5 tools, Podman image, README, execution traces, 7 failure cases, 13 eval cases (9/13 pass) |
| HW3 Enhancement | 2026-12-06 | Self-reflection; 21 cases × 3 runs; 52.4 % → 95.2 % |
| HW4 Final | 2026-12-27 | Fixed PEAS; ask-or-act rule and check (h) (case 16); amounts in words; 23 cases; technical report; self-evaluation |

## 12. Evaluation Plan

- **Unit and agent-loop tests** (50, no LLM; scripted fake LLM): tools, loop control, error handling, every reflection check. Run on every push inside Podman.
- **End-to-end test set** (`tests/eval_cases.json`, 23 cases): adds, Chinese and word amounts, queries, conversions, corrections, deletes, missing amounts, off-topic. Each case starts from a fresh database and is scored automatically (saved records, numbers in the reply, tools called, conversion amounts). Every case runs **3 times**, because the model's output varies.
- **Performance measures** (section 2.1) plus **engineering metrics**: tool success rate, LLM calls per request, reflections fired.
- **Before/after:** `--reflection off` runs the HW2 agent on the same cases (HW3 experiment).

## 13. Risks and Limitations

| Risk | Impact | Mitigation (status) |
|---|---|---|
| Model guesses amounts or values between tools | Wrong records or conversions | Reflection checks (a), (g), (e) — solved on the test set |
| Correction saved as new record, or answered with a question | Wrong total / task not done | Checks (b), (h) and the ask-or-act rule |
| Model loops or keeps revising | Slow or no answer | 5 tool steps, 2 answer revisions |
| Exchange-rate API down | No conversion | Cached rate, then built-in rate, with a warning |
| Rules are fixed lists | Unusual wording ("my bad, 200") not recognised as a correction | Lists in English and Chinese; documented limitation |
| Small local model is slow on CPU | Long waits | 7B Q4 model; average latency measured |

**Limitations:** one user, text only, fixed categories and three currencies; no receipts or bank import; amounts in words are read only from 10 upward ("一本書" is a count, not a price); the test set is small and written by the developer.
