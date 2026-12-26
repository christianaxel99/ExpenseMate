# ExpenseMate: Technical Report

<div class="meta"><span>Dec 27, 2026</span><span>@Axel</span><span>Student ID 411385061</span><span>Final project (HW4), part B</span></div>

<div class="repo"><b>GitHub repository:</b> <a href="https://github.com/christianaxel99/ExpenseMate">https://github.com/christianaxel99/ExpenseMate</a><br>The planning document (part A) says <i>what</i> and <i>why</i>; this report says <i>how</i>. Test results are in the self-evaluation report (part D). File names refer to the repository.</div>

## 1. System Overview

ExpenseMate is a command-line expense tracker that understands ordinary sentences in English and Chinese. It is a **single tool-using ReAct agent**: a local LLM (`qwen2.5:7b` on Ollama) decides which tool to call; the agent runs the tool and returns the result; this repeats until the LLM answers. Five tools store, query, correct and delete records in SQLite and convert currencies. A **self-reflection** layer of rule-based checks reviews every planned write and every draft answer, and sends a critique back to the LLM when something is wrong. The agent runs in a **Podman** container; the LLM server runs on the host.

| | |
|---|---|
| Code | Python 3.12, ~1,100 lines in `src/expensemate/` (no agent framework) |
| Tests | 50 unit/agent-loop tests (no LLM) + 23 end-to-end cases run with the real model |
| Final result | 69/69 = 100 % of test runs passed (see part D) |

## 2. System Architecture

![ExpenseMate system architecture](architecture.svg)

| Layer | Runs where | Contents |
|---|---|---|
| Interface | container | `main.py`: CLI chat, `--trace`, saves each trace to `logs/trace-YYYY-MM-DD.jsonl` |
| Agent | container | `agent.py` (loop), `reflection.py` (checks), `prompts.py` (system prompt) |
| Tools | container | `tools.py` (5 tools + JSON schemas), `db.py` (SQLite) |
| Storage | volume `/data` | `expenses.db` (records + rate cache), trace logs |
| LLM | host | Ollama serving `qwen2.5:7b`, reached at `host.containers.internal:11434` |
| External | internet | `open.er-api.com` exchange rates (no key) |

## 3. Component Architecture

| File | Lines | Responsibility |
|---|---|---|
| `agent.py` | ~240 | `OllamaLLM` wrapper (so tests can swap in a fake), `ExpenseAgent.handle()` loop, history trimming, statistics, `format_trace()` |
| `reflection.py` | ~310 | `Reflector.check_tool_call()` and `check_answer()`; number extraction (digits and words); helpers |
| `tools.py` | ~310 | `Toolbox.run(name, args)` with input normalisation, the five tools, rate lookup with cache/fallback, `TOOL_SCHEMAS` for the LLM |
| `db.py` | ~100 | Schema, insert/get/update/delete, amounts as integer cents |
| `prompts.py` | ~50 | System prompt with today's date, categories and the ask-or-act rule |
| `config.py` | ~30 | Settings from environment variables, categories, currencies, fallback rates |
| `main.py` | ~65 | CLI chat |

Design choices: the LLM is behind a one-method interface (`chat(messages, tools)`), so the whole loop is tested with a scripted fake LLM; every tool returns `{"ok": true, ...}` or `{"ok": false, "error": ...}` and never raises into the loop.

## 4. Agent Workflow

```
user message
  └─► history += message
      loop:
        LLM(system prompt + history + tool schemas)
        ├─ tool calls planned ──► for each call:
        │                           reflection.check_tool_call ─ problem ─► tool NOT run,
        │                           │                                       critique = observation
        │                           └─ ok ─► Toolbox.run ─► observation
        │                         (step limit: 5 tool rounds)
        └─ text (draft answer) ─► reflection.check_answer
                                  ├─ problem and revisions < 2 ─► critique to LLM, loop again
                                  ├─ problem, out of revisions, unsafe ─► safe fallback reply
                                  └─ ok ─► final answer
```

**Example (eval case 18, final run, real trace): the model asks for confirmation, check (h) sends it back, the record is deleted.**

```
[User Input]   Remove the MRT expense
[Decision 1]   call query_expenses
[Tool Call]    query_expenses({"date": "today"})
[Observation]  {"ok": true, "filters": {"start_date": "2026-12-23", "end_date": "2026-12-23", "category": null, "keyword": null}, "count": 2, "totals": {"TWD": 150}, "by_category": {"Transport": {"TWD": 30}, "Food": {"TWD": 120}}, "records": [{"id": 1, "amount": 30, "currency": "TWD", "category": "Transport", "date": "2026-12-23", "note": "MRT"}, {"id": 2, "amount": 120, "currency": "TWD", "category": "Food", "date": "2026-12-23", "note": "lunch"}], "records_shown": 2}
[Reflection]   (answer) Reflection on your draft answer: The user asked to delete it and exactly one record matches: id 1 (MRT 30 TWD, 2026-12-23). Do not ask for confirmation: call delete_expense with record_id 1, then confirm what was deleted. Revise: call a tool if needed, then write the corrected answer.
[Decision 2]   call delete_expense
[Tool Call]    delete_expense({"record_id": 1})
[Observation]  {"ok": true, "deleted": {"id": 1, "amount": 30, "currency": "TWD", "category": "Transport", "date": "2026-12-23", "note": "MRT"}}
[Final Answer] The MRT expense of 30 TWD on 2026-12-23 has been removed from your records.
[Stats]        {"latency_s": 5.43, "llm_calls": 4, "tool_calls": 2, "tool_errors": 0, "reflections": 1}

(case 16, final run: the prompt rule alone was enough)
[User Input]   actually the taxi was 200
[Decision 1]   call update_expense
[Tool Call]    update_expense({"record_id": 1, "amount": 200})
[Observation]  {"ok": true, "record": {"id": 1, "amount": 200, "currency": "TWD", "category": "Transport", "date": "2026-12-23", "note": "taxi"}}
[Final Answer] I've updated your taxi expense to 200 TWD.
[Stats]        {"latency_s": 3.91, "llm_calls": 2, "tool_calls": 1, "tool_errors": 0, "reflections": 0}
```

## 5. LLM Configuration

| Setting | Value | Why |
|---|---|---|
| Model | `qwen2.5:7b`, Q4_K_M, 4.7 GB | Native tool calling at 7B; fits a laptop; used since HW2 (only this model was evaluated) |
| Server | Ollama (host), `OLLAMA_HOST` | Local and free; expense data never leaves the machine |
| Temperature | 0 | As repeatable as possible (output still varies a little, so each test runs 3 times) |
| Tool calling | Ollama native `tools=` with JSON schemas | No text parsing of "Action:" lines |
| Context | system prompt + last 10 user turns (cut only at user messages, so a tool call is never separated from its result) | Enough for follow-ups, small prompt |

The model can be changed with `OLLAMA_MODEL`; other tool-calling models work but were not evaluated.

## 6. Tool Design

| Tool | Input | Output | Error handling |
|---|---|---|---|
| `add_expense` | amount, category, note, currency (TWD), date (today) | saved record with id | amount ≤ 0 or not a number; unknown category/currency; invalid or future date |
| `query_expenses` | period (`today`, `yesterday`, `this_week`, `last_week`, `this_month`, `last_month`, `all`), or start/end date, or `date`; category; keyword | count, totals per currency, totals per category, up to 20 records | nothing found → count 0; bad period or date → error |
| `update_expense` | record_id + any of amount, category, note, currency, date | updated record | record not found; nothing to change; same validation as add |
| `delete_expense` | record_id | deleted record | record not found |
| `convert_currency` | amount, from_currency, to_currency (TWD, IDR, USD) | converted amount, rate, source (`live`, `cache`, `fallback`) | API down → last cached rate → built-in approximate rate, with a warning; amount ≤ 0 → error |

Inputs are normalised before validation: "NTD"/"NT" → TWD, "rupiah"/"Rp" → IDR, categories case-insensitive, "1,200" → 1200, "today"/"yesterday" → ISO date. Tool errors go back to the LLM as observations, so it can fix the call (e.g. a wrong record id is followed by a lookup).

## 7. Memory Design

| Memory | Where | Content | Lifetime |
|---|---|---|---|
| Long-term | SQLite `expenses` table (`/data/expenses.db`) | `id, amount_cents, currency, category, date, note, created_at` | permanent (volume) |
| Rate cache | SQLite `rate_cache` | last live rates per base currency | permanent |
| Short-term | `ExpenseAgent.history` | messages, tool calls and results of the last 10 user turns | session |
| Session records | `ExpenseAgent.session_records` | records saved this session | session |

Amounts are integer cents, so sums are exact (no floating-point errors). Session records let the reflection checks know which record "actually it was 200" refers to. No cross-session chat memory: the database already holds everything that must persist.

## 8. RAG Design

**Not applicable.** The agent needs no document knowledge: its domain knowledge (8 categories, 3 currencies, date words) fits in the system prompt, and the user's data is reached exactly through `query_expenses`. Retrieval by similarity would be less exact than SQL for sums.

## 9. Prompt / Agent Logic

**System prompt** (`prompts.py`, summarised): role; today's date and weekday; "use tools for every number, never do arithmetic"; one `add_expense` per item; category list and defaults; "if the amount or item is missing, ask"; how to find a record id; the **ask-or-act rule** (added in HW4: act when the user's words plus a lookup give everything needed; ask only when a needed value is missing and no tool can supply it; never ask about defaults or things a tool can look up); reply style; cached-rate warning; off-topic refusal.

**Self-reflection checks** (`reflection.py`). The checks are code, not a second LLM call: on a 7B model, asking the same model to judge itself is slow and unreliable, while rules cost nothing when a step is fine and give the same verdict every time. The LLM still does the revision.

| Check | When | Rule | Added |
|---|---|---|---|
| (a) amount grounding | before `add_expense` / `update_expense` | amount must appear in the user's message (digits or words ≥ 10) | HW3, words HW4 |
| (b) correction → update | before `add_expense` | correction words after a record was saved this session → update that record (the model may overrule by repeating the call) | HW3 |
| (g) dependent values | before `convert_currency` | amount must come from a result known before this step; if planned together with `query_expenses`, blocked and given the real total | HW3 |
| **(g') repair** | before `convert_currency` | if (g) fires and the queried total (one currency, same as `from_currency`) is already known this turn, the call runs with that total instead of being blocked | **HW4** |
| (e) number grounding | draft answer | every number (decimals always, integers ≥ 10) must appear in user messages or tool results | HW3 |
| (c) no id questions | draft answer | do not ask the user for a record id | HW3 |
| (d), (f) no false claims | draft answer | "I've updated…", "Let me delete…" need that tool to have succeeded | HW3 |
| **(h) act, don't ask** | draft answer | a correction of a session record that gives a new amount, or a delete request where the lookup found one record (or only one named in the message), must not be answered with only a question; the critique names the record id (and amount) to use | **HW4** |

**Why (g') and the delete part of (h) were added.** The first HW4 evaluation run, after adding the ask-or-act rule to the prompt, found two regressions: the model now looked up the record before deleting (no more wrong-id errors) but then asked "Do you want to delete it?" (cases 10, 18, 0/3); and in case 08 it ignored the convert critique and kept writing a made-up number, so the safe fallback reply was sent. Re-running those cases with the old prompt showed the deletes were caused by the new prompt text, while case 08 also failed 1 of 2 runs with the old prompt, so it was an existing weakness. Where only one value is correct (the queried total) the code now uses it directly; where the target record is certain, a confirmation question is sent back. A real choice (several matching records) may still be asked. A second run then showed one more gap: in case 18 the lookup listed all of today's records instead of searching for "MRT", so the delete check also accepts the one record whose note is named in the user's message.

**Amounts in words (HW4).** `word_numbers_in()` reads Chinese numerals (一百, 兩百五十, 一萬兩千) and English number words (fifty, one hundred twenty, a hundred). Values below 10 are ignored so that counts ("一本書", "two coffees") never make a guessed price look grounded. Words are read only from the user's messages and tool results, never from the model's draft (a reply such as 「十分抱歉」 is not the number 10).

**Loop control.** Max 5 tool rounds; max 2 answer revisions; blocked calls count as rounds; after the last revision a draft that still has invented numbers or false claims is replaced by "Sorry, I could not work out a reliable answer…". `EXPENSEMATE_REFLECTION=off` gives the HW2 agent for comparison.

## 10. Container / Deployment

`Containerfile`: `python:3.12-slim`, installs `requirements.txt` (`ollama`, `pytest`), copies `src/`, `tests/`, `run.py`; sets `OLLAMA_HOST=http://host.containers.internal:11434`, `EXPENSEMATE_DB=/data/expenses.db`, `EXPENSEMATE_LOG_DIR=/data/logs`; `VOLUME /data`; entry point `python run.py`.

```
podman build -t expensemate .
podman run -it --rm -v expensemate-data:/data expensemate            # chat
podman run -it --rm -v expensemate-data:/data expensemate --trace    # chat + trace
podman run --rm --entrypoint python expensemate -m pytest -q         # tests
```

**Continuous integration:** `.github/workflows/podman.yml` runs on every push on a GitHub Ubuntu server: `podman build`, the 50 tests inside the container, and one chat message with no LLM server, which must give the "could not reach the language model" reply instead of crashing. (On my own laptop WSL cannot be installed because of a damaged Windows component, so the Podman machine runs in CI; the agent itself was run locally with the same code.)

## 11. Error Handling

| Failure | Where handled | Behaviour |
|---|---|---|
| LLM server unreachable | `agent.handle` | Clear message to start Ollama; if nothing ran yet, the turn is removed from history |
| Invalid tool input (bad amount, category, date, currency) | `tools.py` validation | `ok: false` + error text → LLM fixes the call or asks |
| Unknown tool or wrong argument names | `Toolbox.run` | error listing the valid tools / arguments |
| Record not found | update/delete | error → LLM looks the record up with `query_expenses` |
| Exchange-rate API down | `_rate` | cached rate, else built-in rate, `source` tells which; reply warns the rate may be outdated |
| Model loops | step limit | stops after 5 tool rounds with an apology |
| Model guesses amounts/values, false claims, asks instead of acting | reflection checks | critique → revision (max 2) → safe fallback reply |
| Unexpected exception in a tool | `Toolbox.run` | caught, returned as an error, never crashes the chat |

HW2 documented seven failure cases with traces (`documents/HW2_report.md`); all observed ones are now handled.

## 12. Evaluation Method

1. **Unit and agent-loop tests** (`tests/test_tools.py`, `test_agent.py`, `test_reflection.py`; 50 tests, < 1 s, no LLM). A scripted fake LLM replays real failures (e.g. case 16) and checks that the critique reaches the model and the revised plan runs. Run on every push inside Podman.
2. **End-to-end evaluation** (`tests/run_eval.py`, 23 cases in `tests/eval_cases.json`). Each case: fresh in-memory database, optional seed records, one or two user turns, automatic scoring of saved records, numbers in the reply, tools called / not called, conversion amounts, question asked. Each case runs 3 times. Results with full traces are saved in `tests/results/`.
3. **Before/after** (HW3): same cases with `--reflection off`.

## 13. System Performance

Final run (`tests/results/eval-20261223-131302-reflection-on.json`, `qwen2.5:7b`, reflection on, 23 cases × 3 runs):

| Metric | HW2 agent (no reflection, 21 cases) | HW3 (21 cases) | Final (23 cases) |
|---|---|---|---|
| Success rate (runs passed) | 33/63 = 52.4 % | 60/63 = 95.2 % | 69/69 = 100 % |
| Cases passed in all 3 runs | 11/21 | 20/21 | 23/23 |
| Average latency per case | 4.0 s | 6.7 s | 6.4 s average; slowest case 15.5 s |
| Average LLM calls per case | 2.0 | 2.9 | 2.65 |
| Tool success rate | 91.7 % | 93.1 % | 100 % (102/102) |
| Reflection critiques fired | — | — | 33 (in 9 of 23 cases) |

Latency is for a whole case (one or two user turns) on a laptop CPU/GPU running the 4-bit model. Details per case are in part D.

## 14. System Limitations

- **Rules, not understanding.** Correction words and number words are fixed lists; "my bad, 200" may not be seen as a correction. Word amounts below 10 are ignored by design.
- **Small model.** `qwen2.5:7b` sometimes takes an extra step (e.g. tries record id 1 before looking it up); results vary slightly between runs.
- **Scope.** One user, CLI only, 8 categories, 3 currencies, no receipts or bank import.
- **Evaluation.** 23 cases written by the developer, 3 runs each; a larger, independent test set would give stronger evidence.
- **Local Podman.** Podman could not run on the development laptop (WSL broken); the container is built and tested in GitHub Actions.

## 15. Installation and Operation

Full steps are in `README.md`; summary:

| Step | Command |
|---|---|
| System requirements | Windows/macOS/Linux, 16 GB RAM recommended, Ollama, Podman (Python 3.12 only without container) |
| Install LLM | `ollama pull qwen2.5:7b` (Ollama running) |
| Install Podman | `podman machine init` and `podman machine start` (Windows/macOS) |
| Get code | `git clone https://github.com/christianaxel99/ExpenseMate` and `cd ExpenseMate` |
| Configure | optional env vars: `OLLAMA_HOST`, `OLLAMA_MODEL`, `EXPENSEMATE_DB`, `EXPENSEMATE_LOG_DIR`, `EXPENSEMATE_MAX_STEPS`, `EXPENSEMATE_REFLECTION`, `EXCHANGE_API_URL` |
| Build | `podman build -t expensemate .` |
| Run | `podman run -it --rm -v expensemate-data:/data expensemate [--trace]` |
| Test | `podman run --rm --entrypoint python expensemate -m pytest -q`; real-model evaluation: `python tests/run_eval.py --repeat 3` |
| Demo | `podman run --rm expensemate --demo --trace`: a scripted 8-turn conversation on an in-memory database (all five tools, a correction, a question when the amount is missing); real output in `documents/demo_transcript.md` |
| Without container | `python -m venv .venv`, activate, `pip install -r requirements.txt`, `python run.py --trace` |

**Expected output:**

```
you> lunch 120, bubble tea 65, MRT 30
ExpenseMate> Saved 3 expenses for today: lunch 120 TWD (Food), bubble tea 65 TWD (Food), MRT 30 TWD (Transport).
```

**Troubleshooting:** "could not reach the language model" → start Ollama; works locally but not in the container → set `OLLAMA_HOST=0.0.0.0` for Ollama and restart it; model not found → `ollama pull qwen2.5:7b`; slow → smaller model via `OLLAMA_MODEL`; "rate may be outdated" → the API was unreachable.
