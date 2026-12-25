"""The agent loop: clean input -> model (+tool calls) -> parse -> validate -> retry -> guardrails."""
import json
import re
import time

from pydantic import ValidationError

from .prompts import SYSTEM, user_prompt
from .schema import TriageResult
from .tools import TOOLS, run_tool

MAX_CHARS = 1200  # context engineering: cap untrusted input so it cannot flood the prompt


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:MAX_CHARS]


def extract_json(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found in reply")
    return json.loads(text[start:end + 1])


def fallback(text: str, reason: str) -> dict:
    return TriageResult(category="other", urgency="medium", summary=text[:200] or "empty complaint",
                        suggested_action="Route to a human reviewer", needs_human_review=True,
                        confidence=0.0, reasoning=reason[:400]).model_dump()


def triage(complaint: str, llm, max_steps: int = 4, max_retries: int = 2) -> dict:
    text = clean(complaint)
    meta = {"tool_calls": 0, "retries": 0, "valid_first_try": False, "steps": 0, "latency_s": 0.0, "fallback": False}
    t0 = time.time()
    if not text:
        meta["fallback"] = True
        return {"result": fallback(text, "empty complaint"), "meta": meta}
    messages = [{"role": "user", "content": user_prompt(text)}]
    known_tickets = set()
    for step in range(max_steps + max_retries):
        meta["steps"] += 1
        resp = llm.complete(SYSTEM, messages, TOOLS)
        if resp.tool_calls:
            results = []
            for call in resp.tool_calls:
                res = run_tool(call.name, call.args)
                meta["tool_calls"] += 1
                known_tickets |= {t["ticket_id"] for t in res.get("open_tickets", [])}
                results.append(res)
            messages.append(llm.assistant_message(resp))
            messages.extend(llm.tool_result_messages(resp.tool_calls, results))
            continue
        try:
            parsed = TriageResult.model_validate(extract_json(resp.text))
        except (ValueError, ValidationError) as err:
            meta["retries"] += 1
            if meta["retries"] > max_retries:
                break
            messages.append(llm.assistant_message(resp))
            messages.append({"role": "user", "content": f"Your reply was invalid ({str(err)[:300]}). Return ONLY a valid JSON object that matches the schema."})
            continue
        if meta["retries"] == 0:
            meta["valid_first_try"] = True
        out = parsed.model_dump()
        if out["duplicate_of"] and out["duplicate_of"] not in known_tickets:
            out["duplicate_of"] = None  # guardrail: reject ticket ids the tools never returned
        meta["latency_s"] = round(time.time() - t0, 3)
        return {"result": out, "meta": meta}
    meta["fallback"] = True
    meta["latency_s"] = round(time.time() - t0, 3)
    return {"result": fallback(text, "model output stayed invalid after retries"), "meta": meta}
