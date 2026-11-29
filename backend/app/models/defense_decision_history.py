from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from ..db.session import Base


class DefenseDecisionHistory(Base):
    __tablename__ = "defense_decision_history"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    thesis_defense_id = Column(Integer, ForeignKey("thesis_defenses.id", ondelete="CASCADE", onupdate="CASCADE"), nullable=False, index=True)
    actor_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL", onupdate="CASCADE"), nullable=True)
    previous_status = Column(String(150), nullable=True)
    new_status = Column(String(150), nullable=True)
    action = Column(String(80), nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    thesis_defense = relationship("ThesisDefense", back_populates="decision_history")
    actor = relationship("User")

    def __repr__(self):
        return (
            f"<DefenseDecisionHistory(id={self.id}, defense_id={self.thesis_defense_id}, "
            f"action='{self.action}')>"
        )
