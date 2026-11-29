from sqlalchemy import Column, Integer, String, Boolean
from sqlalchemy.orm import relationship

from ..db.session import Base


class Room(Base):
    __tablename__ = "rooms"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(120), nullable=False, unique=True, index=True)
    location = Column(String(255), nullable=True)
    capacity = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    thesis_defenses = relationship("ThesisDefense", back_populates="room")

    def __repr__(self):
        return f"<Room(id={self.id}, name='{self.name}')>"
