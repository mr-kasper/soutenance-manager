from datetime import time

from pydantic import BaseModel

from ..models.professor_availability import WeekDay


class ProfessorAvailabilityBase(BaseModel):
    day_of_week: WeekDay
    start_time: time
    end_time: time
    is_available: bool = True


class ProfessorAvailabilityCreate(ProfessorAvailabilityBase):
    professor_id: int


class ProfessorAvailabilityUpdate(BaseModel):
    day_of_week: WeekDay | None = None
    start_time: time | None = None
    end_time: time | None = None
    is_available: bool | None = None


class ProfessorAvailability(ProfessorAvailabilityBase):
    id: int
    professor_id: int

    class Config:
        from_attributes = True
