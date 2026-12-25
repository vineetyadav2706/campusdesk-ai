"""Rule-based stand-in for an LLM. Same interface, no API key.

It gives the evaluation a baseline to beat and lets the tests run offline
through the full tool-calling loop."""
import json
import re

from .llm import LLMResponse, ToolCall

ROOM_RE = re.compile(r"\b((?:[A-C]|LAB|LIB-RR)-?\d{1,3})\b", re.I)

KEYWORDS = {
    "safety_security": ["stuck", "locked in", "jammed", "stolen", "theft", "cctv", "emergency exit", "fire", "smoke", "harass", "unsafe"],
    "timetable_room": ["timetable", "scheduled", "double booked", "clash", "slot", "allotted", "allocation", "capacity"],
    "electrical": ["socket", "spark", "tube light", "street light", "bulb", "wiring", "electric", "power cut", "flicker", "lights in"],
    "water_plumbing": ["leak", "tap", "pipe", "drain", "flood", "no water", "water cooler", "washroom tap"],
    "network_it": ["wifi", "wi-fi", "internet", "network", "portal", "router", "lan ", "log in", "login"],
    "hvac_ventilation": [" ac ", "a/c", "air condition", " fan ", "ventilation", "too hot", "extremely hot", "heating"],
    "furniture_equipment": ["projector", "bench", "chair", "desk", "whiteboard", "microphone", "mic ", "speaker", "screen"],
    "cleanliness": ["dirty", "garbage", "smell", "dust", "trash", "cockroach", "not been cleaned", "stain"],
}
HIGH = ["spark", "smoke", "fire", "flood", "leaking from the ceiling", "stuck", "shock", "injur", "exam", "immediately", "emergency", "blocked", "stolen", "have a test"]
LOW = ["would be nice", "suggest", "please paint", "peeling", "faded", "can you share", "contact number", "slow"]


def _classify(text):
    t = f" {text.lower()} "
    scores = {c: sum(k in t for k in kws) for c, kws in KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "other"


def _urgency(text):
    t = text.lower()
    if any(k in t for k in HIGH):
        return "high"
    if any(k in t for k in LOW):
        return "low"
    return "medium"


class BaselineLLM:
    def complete(self, system, messages, tools):
        user_text = messages[0]["content"]
        tool_msgs = [m for m in messages if m["role"] == "tool"]
        room = ROOM_RE.search(user_text)
        if room and tools and not tool_msgs:
            rid = room.group(1).upper()
            calls = [ToolCall("b1", "lookup_room", {"room_id": rid}), ToolCall("b2", "find_open_tickets", {"room_id": rid})]
            return LLMResponse("", calls, None)
        complaint = user_text.split("<complaint>")[-1].split("</complaint>")[0].strip()
        category, urgency = _classify(complaint), _urgency(complaint)
        dup = None
        for m in tool_msgs:
            data = json.loads(m["content"])
            for tk in data.get("open_tickets", []):
                if tk["category"] == category:
                    dup = tk["ticket_id"]
        out = {"category": category, "urgency": urgency, "summary": complaint[:120],
               "suggested_action": "Assign to the responsible facilities team",
               "duplicate_of": dup, "needs_human_review": category == "other",
               "confidence": 0.5, "reasoning": "keyword rules (baseline)"}
        return LLMResponse(json.dumps(out), [], None)

    def assistant_message(self, resp):
        return {"role": "assistant", "content": "__tool_call__"}

    def tool_result_messages(self, calls, results):
        return [{"role": "tool", "content": json.dumps(r)} for r in results]
