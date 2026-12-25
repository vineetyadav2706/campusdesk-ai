import json

import pytest
from pydantic import ValidationError

from campusdesk.baseline import BaselineLLM
from campusdesk.llm import LLMResponse, ToolCall
from campusdesk.schema import TriageResult
from campusdesk.tools import find_open_tickets, lookup_room, run_tool
from campusdesk.triage import MAX_CHARS, clean, extract_json, triage

GOOD = {"category": "electrical", "urgency": "high", "summary": "s", "suggested_action": "a",
        "duplicate_of": None, "needs_human_review": False, "confidence": 0.9, "reasoning": "r"}


class ScriptedLLM:
    """Returns pre-written replies so the agent loop can be tested without an API."""
    def __init__(self, replies):
        self.replies, self.calls = list(replies), 0

    def complete(self, system, messages, tools):
        self.calls += 1
        return self.replies.pop(0)

    def assistant_message(self, resp):
        return {"role": "assistant", "content": resp.text or "tool"}

    def tool_result_messages(self, calls, results):
        return [{"role": "tool", "content": json.dumps(r)} for r in results]


def text(d):
    return LLMResponse(json.dumps(d))


def test_schema_rejects_bad_category_and_confidence():
    with pytest.raises(ValidationError):
        TriageResult(**{**GOOD, "category": "banana"})
    with pytest.raises(ValidationError):
        TriageResult(**{**GOOD, "confidence": 1.5})


def test_tools_return_grounded_data():
    assert lookup_room("b-204")["capacity"] == 80
    assert "error" in lookup_room("Z-999")
    assert find_open_tickets("B-204")["open_tickets"][0]["ticket_id"] == "T-1001"
    assert "error" in run_tool("does_not_exist", {})
    assert "error" in run_tool("lookup_room", {"wrong_arg": 1})


def test_clean_and_extract_json():
    assert clean("  a \n\n b\t c ") == "a b c"
    assert len(clean("x" * 5000)) == MAX_CHARS
    assert extract_json('Sure! {"a": 1} hope that helps')["a"] == 1
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_baseline_runs_full_tool_loop_and_finds_duplicate():
    out = triage("Lights in B-204 keep flickering since yesterday.", BaselineLLM())
    assert out["result"]["category"] == "electrical"
    assert out["result"]["duplicate_of"] == "T-1001"
    assert out["meta"]["tool_calls"] == 2 and out["meta"]["valid_first_try"]


def test_retry_on_invalid_json_then_success():
    llm = ScriptedLLM([LLMResponse("not json at all"), text(GOOD)])
    out = triage("sparks", llm)
    assert out["meta"]["retries"] == 1 and not out["meta"]["valid_first_try"]
    assert out["result"]["category"] == "electrical" and not out["meta"]["fallback"]


def test_fallback_after_repeated_invalid_output():
    llm = ScriptedLLM([LLMResponse("bad")] * 6)
    out = triage("sparks", llm)
    assert out["meta"]["fallback"] and out["result"]["needs_human_review"]


def test_hallucinated_duplicate_id_is_removed():
    llm = ScriptedLLM([text({**GOOD, "duplicate_of": "T-9999"})])
    assert triage("sparks", llm)["result"]["duplicate_of"] is None


def test_real_duplicate_id_from_tool_result_is_kept():
    calls = LLMResponse("", [ToolCall("1", "find_open_tickets", {"room_id": "B-204"})])
    llm = ScriptedLLM([calls, text({**GOOD, "duplicate_of": "T-1001"})])
    assert triage("lights flicker in B-204", llm)["result"]["duplicate_of"] == "T-1001"


def test_empty_complaint_goes_to_human():
    out = triage("   ", BaselineLLM())
    assert out["meta"]["fallback"] and out["result"]["needs_human_review"]


# ---- provider adapters: tested against fake SDK clients (no network, no API key) ----
from types import SimpleNamespace as NS

from campusdesk.llm import AnthropicLLM, OpenAICompatLLM


def test_anthropic_adapter_parses_tool_use_and_builds_result_message():
    blocks = [NS(type="text", text="checking"), NS(type="tool_use", id="tu_1", name="lookup_room", input={"room_id": "B-204"})]
    llm = AnthropicLLM.__new__(AnthropicLLM)
    llm.model = "m"
    llm.client = NS(messages=NS(create=lambda **kw: NS(content=blocks)))
    resp = llm.complete("sys", [{"role": "user", "content": "x"}], [{"name": "lookup_room", "description": "d", "parameters": {"type": "object"}}])
    assert resp.tool_calls[0].name == "lookup_room" and resp.tool_calls[0].args == {"room_id": "B-204"}
    msg = llm.tool_result_messages(resp.tool_calls, [{"ok": 1}])[0]
    assert msg["content"][0]["type"] == "tool_result" and msg["content"][0]["tool_use_id"] == "tu_1"


def test_openai_adapter_parses_tool_calls_and_builds_result_message():
    tc = NS(id="c1", function=NS(name="find_open_tickets", arguments='{"room_id": "B-204"}'))
    message = NS(content=None, tool_calls=[tc])
    llm = OpenAICompatLLM.__new__(OpenAICompatLLM)
    llm.model = "m"
    llm.client = NS(chat=NS(completions=NS(create=lambda **kw: NS(choices=[NS(message=message)]))))
    resp = llm.complete("sys", [{"role": "user", "content": "x"}], [{"name": "find_open_tickets", "description": "d", "parameters": {"type": "object"}}])
    assert resp.tool_calls[0].args == {"room_id": "B-204"}
    assert llm.assistant_message(resp)["tool_calls"][0]["id"] == "c1"
    assert llm.tool_result_messages(resp.tool_calls, [{"ok": 1}])[0]["tool_call_id"] == "c1"
