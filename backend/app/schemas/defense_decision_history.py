from datetime import datetime

from pydantic import BaseModel


class DefenseDecisionHistoryBase(BaseModel):
    previous_status: str | None = None
    new_status: str | None = None
    action: str
    notes: str | None = None


class DefenseDecisionHistory(DefenseDecisionHistoryBase):
    id: int
    thesis_defense_id: int
    actor_id: int | None = None
    created_at: datetime

    class Config:
        from_attributes = True
