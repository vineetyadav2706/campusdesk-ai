"""Thin provider adapters so the agent loop is identical for every model.

anthropic : Claude via the Anthropic SDK
openai    : any OpenAI-compatible API (OpenAI, Groq, Gemini compat endpoint, OpenRouter, local Ollama)
baseline  : offline keyword model used for tests and as an evaluation baseline
"""
import json
import os
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list = field(default_factory=list)
    raw: Any = None


class AnthropicLLM:
    def __init__(self, model=None):
        import anthropic  # imported lazily so tests do not need it
        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.model = model or os.getenv("LLM_MODEL", "claude-haiku-5-5")

    def complete(self, system, messages, tools):
        kwargs = dict(model=self.model, max_tokens=1024, temperature=0, system=system, messages=messages)
        if tools:
            kwargs["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]
        r = self.client.messages.create(**kwargs)
        text = "".join(b.text for b in r.content if b.type == "text")
        calls = [ToolCall(b.id, b.name, dict(b.input)) for b in r.content if b.type == "tool_use"]
        return LLMResponse(text, calls, r.content)

    def assistant_message(self, resp):
        return {"role": "assistant", "content": resp.raw}

    def tool_result_messages(self, calls, results):
        blocks = [{"type": "tool_result", "tool_use_id": c.id, "content": json.dumps(r)} for c, r in zip(calls, results)]
        return [{"role": "user", "content": blocks}]


class OpenAICompatLLM:
    def __init__(self, model=None):
        from openai import OpenAI
        self.model = model or os.getenv("LLM_MODEL")
        if not self.model:
            raise ValueError("Set LLM_MODEL for the openai provider (for example gpt-4o-mini or llama-3.3-70b-versatile)")
        self.client = OpenAI(base_url=os.getenv("LLM_BASE_URL") or None)  # reads OPENAI_API_KEY

    def complete(self, system, messages, tools):
        kwargs = dict(model=self.model, temperature=0, max_tokens=800, messages=[{"role": "system", "content": system}] + messages)
        if tools:
            kwargs["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}} for t in tools]
        m = self.client.chat.completions.create(**kwargs).choices[0].message
        calls = [ToolCall(tc.id, tc.function.name, json.loads(tc.function.arguments or "{}")) for tc in (m.tool_calls or [])]
        return LLMResponse(m.content or "", calls, m)

    def assistant_message(self, resp):
        m = resp.raw
        msg = {"role": "assistant", "content": m.content or ""}
        if m.tool_calls:
            msg["tool_calls"] = [{"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}} for tc in m.tool_calls]
        return msg

    def tool_result_messages(self, calls, results):
        return [{"role": "tool", "tool_call_id": c.id, "content": json.dumps(r)} for c, r in zip(calls, results)]


def get_llm(provider=None, model=None):
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    provider = (provider or os.getenv("LLM_PROVIDER", "baseline")).lower()
    if provider == "anthropic":
        return AnthropicLLM(model)
    if provider == "openai":
        return OpenAICompatLLM(model)
    if provider == "baseline":
        from .baseline import BaselineLLM
        return BaselineLLM()
    raise ValueError(f"unknown provider '{provider}' (use anthropic, openai or baseline)")
