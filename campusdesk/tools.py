"""Tools the model can call. They read local JSON so results are grounded in real data."""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def _load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def lookup_room(room_id: str) -> dict:
    room_id = room_id.strip().upper()
    for room in _load("rooms.json"):
        if room["room_id"] == room_id:
            return room
    return {"error": f"room '{room_id}' not found"}


def find_open_tickets(room_id: str) -> dict:
    room_id = room_id.strip().upper()
    tickets = [t for t in _load("tickets.json") if t["room_id"] == room_id and t["status"] == "open"]
    return {"room_id": room_id, "open_tickets": tickets}


EXECUTORS = {"lookup_room": lookup_room, "find_open_tickets": find_open_tickets}

TOOLS = [
    {
        "name": "lookup_room",
        "description": "Get facts about a room (block, floor, capacity, owning department, facility manager). Call when the complaint mentions a room id such as B-204 or LAB-1.",
        "parameters": {"type": "object", "properties": {"room_id": {"type": "string", "description": "Room id, e.g. B-204"}}, "required": ["room_id"]},
    },
    {
        "name": "find_open_tickets",
        "description": "List open maintenance tickets for a room, used to detect duplicate complaints. Call when the complaint mentions a room id.",
        "parameters": {"type": "object", "properties": {"room_id": {"type": "string", "description": "Room id, e.g. B-204"}}, "required": ["room_id"]},
    },
]


def run_tool(name: str, args: dict) -> dict:
    fn = EXECUTORS.get(name)
    if fn is None:
        return {"error": f"unknown tool '{name}'"}
    try:
        return fn(**args)
    except Exception as exc:  # never let a tool crash the agent loop
        return {"error": f"{type(exc).__name__}: {exc}"}
