"""Output contract the LLM must follow. Anything that fails validation is retried."""
from typing import Literal, Optional
from pydantic import BaseModel, Field

Category = Literal[
    "electrical", "water_plumbing", "network_it", "hvac_ventilation",
    "furniture_equipment", "cleanliness", "safety_security", "timetable_room", "other",
]
Urgency = Literal["low", "medium", "high"]
CATEGORIES = list(Category.__args__)
URGENCIES = list(Urgency.__args__)


class TriageResult(BaseModel):
    category: Category
    urgency: Urgency
    summary: str = Field(max_length=200)
    suggested_action: str = Field(max_length=240)
    duplicate_of: Optional[str] = None
    needs_human_review: bool = False
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(max_length=400)
