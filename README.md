# CampusDesk AI

LLM-powered triage for campus facility complaints. Give it a complaint such as *"Sparks coming from the socket in B-204, please send someone"* and it returns a validated JSON ticket: category, urgency, summary, suggested action, duplicate detection and a human-review flag.

It grew out of my team project, the **Campus Resource Optimization System** (React, FastAPI, MongoDB), which tracks complaints but sorts them by hand. CampusDesk AI is the LLM layer that could sit in front of it.

**One line:** an LLM agent that triages campus complaints using tool calling against room and ticket data, strict JSON validation with retries, and a measured evaluation against a baseline.

## What makes it an LLM project (not just an API call)

| Technique | Where |
|---|---|
| **Prompt framework**: role, category taxonomy, urgency rubric, rules, few-shot examples, strict JSON contract | `campusdesk/prompts.py` |
| **Tool integration**: the model calls `lookup_room` and `find_open_tickets` and uses the results | `campusdesk/tools.py`, `campusdesk/triage.py` |
| **Context engineering**: input cleaning and a character cap, complaint wrapped in tags and treated as untrusted data, only grounded facts allowed | `triage.py`, `prompts.py` |
| **Structured output + self-repair**: pydantic validation, the validation error is fed back for up to 2 retries, then a safe human-review fallback | `schema.py`, `triage.py` |
| **Guardrails**: a `duplicate_of` ticket id is dropped unless a tool actually returned it; prompt-injection rule in the system prompt | `triage.py`, `prompts.py` |
| **Evaluations**: 44 hand-labelled complaints, accuracy, macro-F1, per-class table, mistakes list, JSON-validity rate, tool-use rate, latency | `eval/run_eval.py`, `data/eval_set.jsonl` |
| **Provider-agnostic**: Claude (Anthropic SDK) or any OpenAI-compatible API (OpenAI, Groq, Gemini, OpenRouter, local Ollama) | `campusdesk/llm.py` |

## How it works

```
complaint text
   |  clean + truncate (1200 chars)
   v
LLM  <--- system prompt (taxonomy, rubric, rules, few-shot)
   |  needs facts? -> tool call: lookup_room / find_open_tickets  (reads data/*.json)
   |  <- tool results go back into the conversation
   v
JSON reply -> pydantic validation -> invalid? feed error back and retry (max 2)
   v
guardrails (drop made-up ticket ids) -> result + meta (tool calls, retries, latency)
```

## Quick start

```bash
git clone https://github.com/vineetyadav2706/campusdesk-ai.git
cd campusdesk-ai
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                                            # 11 tests, no API key needed
python eval/run_eval.py --provider baseline          # offline baseline evaluation
```

Run with a real LLM (copy `.env.example` to `.env` and add your key, or export variables):

```bash
# Claude
export ANTHROPIC_API_KEY=your-key
python cli.py "Sparks coming from the socket in B-204" --provider anthropic

# Any OpenAI-compatible API, e.g. Groq
export OPENAI_API_KEY=your-key LLM_BASE_URL=https://api.groq.com/openai/v1 LLM_MODEL=llama-3.3-70b-versatile
python cli.py "Sparks coming from the socket in B-204" --provider openai

# Local and free with Ollama (after `ollama pull llama3.1`)
export OPENAI_API_KEY=ollama LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=llama3.1
python cli.py "Sparks coming from the socket in B-204" --provider openai
```

Evaluate a model: `python eval/run_eval.py --provider anthropic` (or `openai`). A report is written to `results/`.

## Results

Evaluation set: 44 synthetic, hand-labelled complaints (32 straightforward, 12 deliberately messy: vague text, Hinglish, cancellations, thanks messages, prompt injection, safety edge cases). Labels are my own judgement, so some are debatable.

| Provider | Category acc. | Category macro-F1 | Urgency acc. | Duplicate acc. | Valid JSON first try |
|---|---|---|---|---|---|
| Keyword baseline (no LLM) | 84.1% | 0.853 | 65.9% | 93.2% | 100% |
| LLM (run the eval and paste your numbers here) | | | | | |

The baseline's keywords were written by me while building the easy half of the set, so it is a fair bar to beat but not an independent one. Its typical failures (see `results/report_baseline.md`): it files "thanks for fixing the projector" as an equipment fault, treats "stuck" in a projector screen as a security emergency, and marks any same-room same-category ticket as a duplicate. These are the cases that need language understanding.

## Limitations

- Small, synthetic evaluation set; real complaints will be noisier. Urgency labels are subjective.
- Duplicate detection only compares a room's open tickets; it does not cluster complaints across rooms.
- No retrieval or memory beyond two small JSON files. A real deployment would query the campus database.

## Ideas for next steps

LLM-as-judge for the free-text fields, confidence calibration, a larger anonymised dataset, a FastAPI endpoint, and wiring it into the Campus Resource Optimization System's complaint API.

## Project structure

```
campusdesk/   llm.py (providers)  prompts.py  tools.py  triage.py  schema.py  baseline.py
data/         rooms.json  tickets.json  eval_set.jsonl
eval/         run_eval.py
tests/        test_campusdesk.py
results/      report_baseline.md / .json
cli.py
```

Author: Vineet Yadav. MIT licence.
