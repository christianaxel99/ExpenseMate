# ExpenseMate — a natural-language expense tracker agent

Type expenses the way you would say them (`lunch 120, MRT 30`) and ask questions
(`How much did I spend on food this week, in rupiah?`). ExpenseMate turns each
sentence into records in a local SQLite database, answers with exact totals and
converts currencies.

It is a single tool-using **ReAct agent**: a local LLM (served by Ollama) decides
which tool to call, the agent runs the tool, gives the result back to the LLM,
and repeats until it can answer. All arithmetic is done by tools, never by the LLM.

Since HW3 the agent also **checks its own work (self-reflection)**: before a
tool runs and before an answer is sent, rule-based checks compare the plan with
what the user said and what the tools returned. If something is wrong (an amount
the user never gave, a correction saved as a new record, a conversion amount
guessed before the total was known, asking the user for an id it can look up,
claiming a change that did not happen, a number no tool produced), the critique
goes back to the LLM, which revises its plan. A draft that still contains invented
numbers after two revisions is never shown to the user.

Final version (HW4): the agent follows a clear **ask-or-act rule** — it finishes a
task when the user's words plus a tool lookup give everything needed (e.g.
"actually the taxi was 200" updates the record at once) and asks only when a needed
value is missing (e.g. "I bought a book"). It also reads amounts written in words
("午餐一百", "coffee fifty").

```
User (CLI) ──► Agent loop (ReAct, max 5 tool steps) ──► Ollama LLM (host)
                   │            │                 ▲
                   │            │                 │ critique
                   │       Self-reflection checks ┘ (before writes / before answering)
                   │            │
                Tools      Chat history (short-term memory)
                   │
     SQLite database (volume)   Exchange-rate API (+ cached / fallback rate)
```

## Repository layout

```
README.md            this file
requirements.txt     Python dependencies
Containerfile        Podman image for the agent application
run.py               starts the command-line chat
src/expensemate/
    agent.py         agent loop, Ollama wrapper, execution trace
    reflection.py    self-reflection checks (HW3)
    tools.py         the 5 tools + their schemas for the LLM
    db.py            SQLite storage (amounts stored as integer cents)
    prompts.py       system prompt
    config.py        settings (environment variables)
    main.py          command-line chat
    demo.py          scripted demo conversation (python run.py --demo)
tests/
    test_tools.py    unit tests for the tools (no LLM needed)
    test_agent.py    agent-loop tests with a scripted fake LLM
    test_reflection.py  self-reflection tests with a scripted fake LLM
    eval_cases.json  23 end-to-end test cases for the real model
    run_eval.py      runs the cases against the real model and scores them
    results/         saved evaluation runs (JSON, with full traces)
documents/
    HW2_report.md    tool definitions, execution trace, failure cases
    HW3_report.md    self-reflection enhancement and before/after experiment
    HW3_report.pdf   the same report as submitted (PDF)
    HW4_planning_document.md/.pdf  final planning document (part A)
    HW4_technical_report.md/.pdf   final technical report (part B)
    HW4_self_evaluation.md/.pdf    test results and self-evaluation (part D)
    architecture.svg               system architecture diagram
    demo_transcript.md             real output of one demo run
    ExpenseMate_demo.mp4           3-minute demo video (English voice, Traditional Chinese captions)
    ExpenseMate_demo.zh-TW.srt     the video's captions as a subtitle file
```

## Tools

| Tool | Purpose | Input | Output | Error handling |
|---|---|---|---|---|
| `add_expense` | Save one expense | amount, category, note, currency (default TWD), date (default today) | the saved record with its id | rejects amount ≤ 0, non-numbers, unknown category/currency, invalid or future dates |
| `query_expenses` | Totals and lists | period (`today`, `this_week`, `last_month`, …), start/end date or one `date`, category, keyword | count, totals per currency, totals per category, up to 20 records | empty result returns count 0; bad period/date returns an error |
| `update_expense` | Correct a record | record_id + fields to change | the updated record | "record not found", "no fields to change" |
| `delete_expense` | Remove a record | record_id | the deleted record | "record not found" |
| `convert_currency` | Convert an amount | amount, from_currency, to_currency (TWD, IDR, USD) | converted amount, rate, rate source | live API → last cached rate → built-in approximate rate, with a warning |

Every tool returns `{"ok": true, ...}` or `{"ok": false, "error": "..."}`; errors
are given back to the LLM as an observation so it can fix the call or ask the user.

## System requirements

- Windows, macOS or Linux, 16 GB RAM recommended
- [Ollama](https://ollama.com) with a tool-calling model (default `qwen2.5:7b`, about 4.7 GB)
- [Podman](https://podman.io) to run the agent in a container
- Python 3.12 only if you run it without the container

## Installation

1. Install Ollama and download the model:
   ```
   winget install Ollama.Ollama
   ollama pull qwen2.5:7b
   ```
2. Install Podman and start its virtual machine (Windows/macOS):
   ```
   winget install RedHat.Podman
   podman machine init
   podman machine start
   ```
3. Get the code:
   ```
   git clone https://github.com/christianaxel99/ExpenseMate
   cd ExpenseMate
   ```

## Dependencies

Python packages (in `requirements.txt`, installed automatically by `podman build`):

| Package | Version | Used for |
|---|---|---|
| `ollama` | >=0.6, <1.0 | Talking to the local Ollama server (chat with tool calling) |
| `pytest` | >=8.0 | Running the unit tests |

Everything else is the Python 3.12 standard library (`sqlite3`, `urllib`, `json`, `re`). The container base image is `python:3.12-slim`. Outside Python, the agent needs Ollama with the `qwen2.5:7b` model (see Installation); the exchange-rate API (open.er-api.com) needs no key, and built-in fallback rates are used when it cannot be reached.

## Build and run (Podman)

```
podman build -t expensemate .
podman run -it --rm -v expensemate-data:/data expensemate
```

Add `--trace` at the end to print every step (decision → tool call → observation):

```
podman run -it --rm -v expensemate-data:/data expensemate --trace
```

The database is kept in the `expensemate-data` volume, so your expenses survive restarts.

## Demo

To see the agent at work without typing anything, run the scripted demo. It plays an
8-turn conversation (log three expenses, correct one, ask the total, convert it to USD,
delete one, a missing amount that the agent asks about, and a summary) on a fresh
in-memory database, so your saved expenses are not touched:

```
podman run --rm expensemate --demo --trace
```

or locally: `python run.py --demo --trace`. It takes about 45 seconds on a laptop
(each turn is one or more calls to the local model). Leave out `--trace` to see only
the conversation. The real output of one run, with notes on what each turn shows, is in
[documents/demo_transcript.md](documents/demo_transcript.md). A narrated video of the
same run is in [documents/ExpenseMate_demo.mp4](documents/ExpenseMate_demo.mp4).

## Run without a container (for development)

```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python run.py --trace
```

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` (container: `http://host.containers.internal:11434`) | where Ollama runs |
| `OLLAMA_MODEL` | `qwen2.5:7b` | model name |
| `EXPENSEMATE_DB` | `data/expenses.db` (container: `/data/expenses.db`) | database file |
| `EXPENSEMATE_LOG_DIR` | `logs` (container: `/data/logs`) | where traces are saved |
| `EXPENSEMATE_MAX_STEPS` | `5` | maximum tool steps per request |
| `EXPENSEMATE_REFLECTION` | `on` | `off` turns the self-reflection checks off (the HW2 agent) |
| `EXCHANGE_API_URL` | `https://open.er-api.com/v6/latest/{base}` | exchange-rate API (free, no key) |

Example: `podman run -it --rm -e OLLAMA_MODEL=llama3.1:8b -v expensemate-data:/data expensemate`

## Test

Unit and agent-loop tests (fast, no Ollama needed):

```
podman run --rm --entrypoint python expensemate -m pytest -q
```
or locally: `python -m pytest -q`

End-to-end evaluation with the real model (needs Ollama running):

```
podman run --rm --entrypoint python expensemate tests/run_eval.py
```
or locally: `python tests/run_eval.py`. Results are saved in `tests/results/`.

HW3 before/after comparison (each case run 3 times, since the model's answers vary):

```
python tests/run_eval.py --reflection off --repeat 3
python tests/run_eval.py --reflection on  --repeat 3
```

Final evaluation (HW4, 23 cases × 3 runs):

```
python tests/run_eval.py --reflection on --repeat 3
```

Automatic check on GitHub: every push runs `.github/workflows/podman.yml` on a
GitHub Ubuntu server. It builds the image with `podman build`, runs the tests inside
the container, and starts the chat once to check that it handles a missing LLM
server without crashing. The result is shown on the repository's **Actions** tab.

## Expected output

```
you> lunch 120, bubble tea 65, MRT 30
ExpenseMate> Saved 3 expenses for 2026-11-19: lunch 120 TWD (Food), bubble tea 65 TWD (Food), MRT 30 TWD (Transport).

you> how much did I spend on food this week in rupiah?
ExpenseMate> You spent 185 TWD on food this week, which is about 102,300 IDR (live rate).
```

(The exact wording depends on the model; the numbers come from the tools.)
Every request's full trace is also saved to `logs/trace-YYYY-MM-DD.jsonl`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `could not reach the language model` | Start Ollama (open the Ollama app or run `ollama serve`) and check `ollama list` shows the model. |
| Works locally but not in the container | Ollama may only listen on 127.0.0.1. Set the Windows environment variable `OLLAMA_HOST=0.0.0.0`, restart Ollama, and try again. |
| `model "qwen2.5:7b" not found` | Run `ollama pull qwen2.5:7b`, or set `OLLAMA_MODEL` to a model you have. |
| Very slow answers | Use a smaller model, e.g. `-e OLLAMA_MODEL=qwen2.5:3b` (accuracy may drop). |
| Conversion says the rate may be outdated | The exchange-rate API could not be reached; the agent used a cached or built-in rate. |
| `podman: command not found` / machine not running | Run `podman machine start`. |

## AI assistance

This project was developed with help from an AI coding assistant (Claude, by
Anthropic), which helped write code, tests and documentation. The project idea,
requirements and design come from my HW1 planning document. I ran the agent,
the tests and the evaluation myself, and reviewed the results reported in
`documents/HW2_report.md`, `documents/HW3_report.md` and the HW4 documents. Commits made with the assistant's help are marked
`Co-Authored-By: Claude` in the history.
