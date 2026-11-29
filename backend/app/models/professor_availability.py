import enum

from sqlalchemy import Column, Integer, Time, Boolean, ForeignKey, Enum as SQLAlchemyEnum
from sqlalchemy.orm import relationship

from ..db.session import Base


class WeekDay(str, enum.Enum):
    monday = "monday"
    tuesday = "tuesday"
    wednesday = "wednesday"
    thursday = "thursday"
    friday = "friday"
    saturday = "saturday"
    sunday = "sunday"


class ProfessorAvailability(Base):
    __tablename__ = "professor_availabilities"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    professor_id = Column(Integer, ForeignKey("professors.user_id", ondelete="CASCADE", onupdate="CASCADE"), nullable=False, index=True)
    day_of_week = Column(SQLAlchemyEnum(WeekDay), nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)

    professor = relationship("Professor", backref="availabilities")

    def __repr__(self):
        return (
            f"<ProfessorAvailability(id={self.id}, professor_id={self.professor_id}, "
            f"day_of_week={self.day_of_week}, {self.start_time}-{self.end_time})>"
        )
