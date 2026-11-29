from datetime import date, time
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from .. import schemas, models
from .. import crud
from ..db.session import get_db
from ..services import jury_ai
from ..dependencies import get_current_user, require_manager

router = APIRouter()

VALID_STATUSES = {"pending", "accepted", "refused", "scheduled", "evaluated"}
TRANSITIONS = {
    "pending": {"accepted", "refused"},
    "accepted": {"scheduled", "refused"},
    "refused": {"pending"},
    "scheduled": {"pending", "evaluated", "refused"},
    "evaluated": set(),
}


def _normalize_status(status: str | None) -> str | None:
    if status is None:
        return None
    normalized = status.lower().strip()
    if normalized == "declined":
        return "refused"
    return normalized


def _can_transition(current_status: str | None, target_status: str) -> bool:
    current = _normalize_status(current_status) or "pending"
    if current == target_status:
        return True
    return target_status in TRANSITIONS.get(current, set())


def _record_history(
    db: Session,
    *,
    defense_id: int,
    actor_id: int,
    previous_status: str | None,
    new_status: str | None,
    action: str,
    notes: str | None = None,
) -> None:
    entry = models.DefenseDecisionHistory(
        thesis_defense_id=defense_id,
        actor_id=actor_id,
        previous_status=previous_status,
        new_status=new_status,
        action=action,
        notes=notes,
    )
    db.add(entry)


def _check_room_exists(db: Session, room_id: int | None) -> None:
    if room_id is None:
        return
    room = db.query(models.Room).filter(models.Room.id == room_id, models.Room.is_active == True).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found or inactive")


def _detect_scheduling_conflicts(
    db: Session,
    *,
    defense_id: int,
    defense_date: date,
    defense_time: time,
    room_id: int,
    jury_professor_ids: list[int],
) -> list[str]:
    conflicts: list[str] = []

    room_conflict = (
        db.query(models.ThesisDefense)
        .filter(
            models.ThesisDefense.id != defense_id,
            models.ThesisDefense.defense_date == defense_date,
            models.ThesisDefense.defense_time == defense_time,
            models.ThesisDefense.room_id == room_id,
            models.ThesisDefense.status == "scheduled",
        )
        .first()
    )
    if room_conflict:
        conflicts.append("Room is already booked for the selected date and time")

    if jury_professor_ids:
        jury_conflict = (
            db.query(models.JuryMember)
            .join(models.ThesisDefense, models.ThesisDefense.id == models.JuryMember.thesis_defense_id)
            .filter(
                models.JuryMember.professor_id.in_(jury_professor_ids),
                models.JuryMember.thesis_defense_id != defense_id,
                models.ThesisDefense.defense_date == defense_date,
                models.ThesisDefense.defense_time == defense_time,
                models.ThesisDefense.status == "scheduled",
            )
            .first()
        )
        if jury_conflict:
            conflicts.append("At least one jury member is already assigned to another defense at this time")

        day_name = [
            models.WeekDay.monday,
            models.WeekDay.tuesday,
            models.WeekDay.wednesday,
            models.WeekDay.thursday,
            models.WeekDay.friday,
            models.WeekDay.saturday,
            models.WeekDay.sunday,
        ][defense_date.weekday()]

        for professor_id in jury_professor_ids:
            slots = (
                db.query(models.ProfessorAvailability)
                .filter(
                    models.ProfessorAvailability.professor_id == professor_id,
                    models.ProfessorAvailability.day_of_week == day_name,
                    models.ProfessorAvailability.is_available == True,
                )
                .all()
            )
            if not slots:
                continue
            is_available = any(slot.start_time <= defense_time <= slot.end_time for slot in slots)
            if not is_available:
                conflicts.append(f"Professor {professor_id} is not available at the selected time")

    return conflicts

# Response model for jury suggestions
class JurySuggestion(BaseModel):
    professor_id: int
    name: str
    reason: str


class DefenseCancelRequest(BaseModel):
    reason: str


class DefenseRescheduleRequest(BaseModel):
    defense_date: date
    defense_time: time
    room_id: int

@router.get("/", response_model=List[schemas.ThesisDefense])
def read_thesis_defenses(
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 100,
    current_user: models.user.User = Depends(require_manager)
):
    """
    Retrieve all thesis defenses.
    """
    defenses = crud.thesis_defense.get_multi(db, skip=skip, limit=limit)
    return defenses


@router.patch("/{defense_id}", response_model=schemas.ThesisDefense)
def update_thesis_defense(
    *,
    db: Session = Depends(get_db),
    defense_id: int,
    defense_in: schemas.ThesisDefenseUpdate,
    current_user: models.user.User = Depends(require_manager)
):
    """
    Update a thesis defense (e.g., to accept/refuse or schedule it).
    """
    defense = crud.thesis_defense.get(db=db, id=defense_id)
    if not defense:
        raise HTTPException(status_code=404, detail="Thesis defense not found")

    update_data = defense_in.model_dump(exclude_unset=True)
    if "status" in update_data:
        update_data["status"] = _normalize_status(update_data["status"])
        if update_data["status"] not in VALID_STATUSES:
            raise HTTPException(status_code=400, detail=f"Invalid status. Allowed values: {sorted(VALID_STATUSES)}")
        if not _can_transition(defense.status, update_data["status"]):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid transition from '{defense.status}' to '{update_data['status']}'",
            )

    target_status = update_data.get("status", defense.status)
    target_date = update_data.get("defense_date", defense.defense_date)
    target_time = update_data.get("defense_time", defense.defense_time)
    target_room_id = update_data.get("room_id", defense.room_id)

    if target_status == "scheduled":
        if not target_date or not target_time or not target_room_id:
            raise HTTPException(status_code=400, detail="Scheduling requires defense_date, defense_time and room_id")
        _check_room_exists(db, target_room_id)

        jury_professor_ids = [jm.professor_id for jm in defense.jury_members]
        conflicts = _detect_scheduling_conflicts(
            db,
            defense_id=defense.id,
            defense_date=target_date,
            defense_time=target_time,
            room_id=target_room_id,
            jury_professor_ids=jury_professor_ids,
        )
        if conflicts:
            raise HTTPException(status_code=409, detail={"message": "Scheduling conflict detected", "conflicts": conflicts})

    previous_status = defense.status
    updated_defense = crud.thesis_defense.update(db=db, db_obj=defense, obj_in=update_data)

    schedule_changed = any(field in update_data for field in ["defense_date", "defense_time", "room_id"])
    status_changed = previous_status != updated_defense.status
    if status_changed or schedule_changed or "cancellation_reason" in update_data:
        action = "status_updated"
        if status_changed and updated_defense.status == "scheduled":
            action = "scheduled"
        elif schedule_changed and updated_defense.status == "scheduled":
            action = "rescheduled"
        elif status_changed and updated_defense.status == "refused":
            action = "refused"
        _record_history(
            db,
            defense_id=updated_defense.id,
            actor_id=current_user.id,
            previous_status=previous_status,
            new_status=updated_defense.status,
            action=action,
            notes=update_data.get("cancellation_reason"),
        )
        db.commit()

    return crud.thesis_defense.get(db=db, id=updated_defense.id)


@router.get("/{defense_id}/jury", response_model=List[schemas.JuryMember])
def read_jury_for_defense(
    *,
    db: Session = Depends(get_db),
    defense_id: int,
    current_user: models.user.User = Depends(require_manager)
):
    """
    Retrieve jury members for a specific thesis defense.
    """
    jury_members = crud.jury_member.get_by_defense(db=db, defense_id=defense_id)
    return jury_members


@router.post("/{defense_id}/jury", response_model=schemas.JuryMember)
def create_jury_member_for_defense(
    *,
    db: Session = Depends(get_db),
    defense_id: int,
    jury_member_in: schemas.JuryMemberCreate,
    current_user: models.user.User = Depends(require_manager)
):
    """
    Assign a professor to the jury for a specific thesis defense.
    """
    # Check if thesis defense exists
    thesis_defense = crud.thesis_defense.get(db=db, id=defense_id)
    if not thesis_defense:
        raise HTTPException(status_code=404, detail="Thesis defense not found")

    # Check if professor exists
    professor = crud.professor.get(db=db, id=jury_member_in.professor_id)
    if not professor:
        raise HTTPException(status_code=404, detail="Professor not found")

    # Ensure the defense_id in path matches the one in the request body
    if jury_member_in.thesis_defense_id != defense_id:
        raise HTTPException(status_code=400, detail="Thesis defense ID in path and body must match.")

    # Check if this professor is already in the jury for this defense
    existing_jury_member = db.query(models.JuryMember).filter(
        models.JuryMember.thesis_defense_id == defense_id,
        models.JuryMember.professor_id == jury_member_in.professor_id
    ).first()
    if existing_jury_member:
        raise HTTPException(status_code=409, detail="Professor already assigned to this jury.")

    if thesis_defense.status == "scheduled" and thesis_defense.defense_date and thesis_defense.defense_time and thesis_defense.room_id:
        conflicts = _detect_scheduling_conflicts(
            db,
            defense_id=thesis_defense.id,
            defense_date=thesis_defense.defense_date,
            defense_time=thesis_defense.defense_time,
            room_id=thesis_defense.room_id,
            jury_professor_ids=[jury_member_in.professor_id],
        )
        if conflicts:
            raise HTTPException(status_code=409, detail={"message": "Scheduling conflict detected", "conflicts": conflicts})

    jury_member = crud.jury_member.create(db=db, obj_in=jury_member_in)
    return jury_member


@router.get("/{defense_id}/history", response_model=List[schemas.DefenseDecisionHistory])
def get_defense_history(
    *,
    db: Session = Depends(get_db),
    defense_id: int,
    current_user: models.user.User = Depends(require_manager),
):
    defense = crud.thesis_defense.get(db=db, id=defense_id)
    if not defense:
        raise HTTPException(status_code=404, detail="Thesis defense not found")

    return sorted(defense.decision_history, key=lambda h: h.created_at, reverse=True)


@router.post("/{defense_id}/cancel", response_model=schemas.ThesisDefense)
def cancel_defense(
    *,
    db: Session = Depends(get_db),
    defense_id: int,
    cancel_in: DefenseCancelRequest,
    current_user: models.user.User = Depends(require_manager),
):
    defense = crud.thesis_defense.get(db=db, id=defense_id)
    if not defense:
        raise HTTPException(status_code=404, detail="Thesis defense not found")
    if defense.status not in {"scheduled", "accepted"}:
        raise HTTPException(status_code=400, detail="Only accepted or scheduled defenses can be cancelled")

    previous_status = defense.status
    updated = crud.thesis_defense.update(
        db=db,
        db_obj=defense,
        obj_in={
            "status": "pending",
            "defense_date": None,
            "defense_time": None,
            "room_id": None,
            "cancellation_reason": cancel_in.reason,
        },
    )

    _record_history(
        db,
        defense_id=updated.id,
        actor_id=current_user.id,
        previous_status=previous_status,
        new_status=updated.status,
        action="cancelled",
        notes=cancel_in.reason,
    )
    db.commit()
    return crud.thesis_defense.get(db=db, id=updated.id)


@router.post("/{defense_id}/reschedule", response_model=schemas.ThesisDefense)
def reschedule_defense(
    *,
    db: Session = Depends(get_db),
    defense_id: int,
    reschedule_in: DefenseRescheduleRequest,
    current_user: models.user.User = Depends(require_manager),
):
    defense = crud.thesis_defense.get(db=db, id=defense_id)
    if not defense:
        raise HTTPException(status_code=404, detail="Thesis defense not found")
    if defense.status == "refused":
        raise HTTPException(status_code=400, detail="Refused defense cannot be rescheduled")

    _check_room_exists(db, reschedule_in.room_id)
    jury_professor_ids = [jm.professor_id for jm in defense.jury_members]
    conflicts = _detect_scheduling_conflicts(
        db,
        defense_id=defense.id,
        defense_date=reschedule_in.defense_date,
        defense_time=reschedule_in.defense_time,
        room_id=reschedule_in.room_id,
        jury_professor_ids=jury_professor_ids,
    )
    if conflicts:
        raise HTTPException(status_code=409, detail={"message": "Scheduling conflict detected", "conflicts": conflicts})

    previous_status = defense.status
    updated = crud.thesis_defense.update(
        db=db,
        db_obj=defense,
        obj_in={
            "status": "scheduled",
            "defense_date": reschedule_in.defense_date,
            "defense_time": reschedule_in.defense_time,
            "room_id": reschedule_in.room_id,
            "cancellation_reason": None,
        },
    )
    _record_history(
        db,
        defense_id=updated.id,
        actor_id=current_user.id,
        previous_status=previous_status,
        new_status="scheduled",
        action="rescheduled",
        notes="Rescheduled by manager",
    )
    db.commit()
    return crud.thesis_defense.get(db=db, id=updated.id)


@router.put("/{defense_id}/jury/{professor_id}", response_model=schemas.JuryMember)
def update_jury_member(
    *,
    db: Session = Depends(get_db),
    defense_id: int,
    professor_id: int,
    jury_member_in: schemas.JuryMemberUpdate,
    current_user: models.user.User = Depends(require_manager)
):
    """
    Update a jury member for a specific thesis defense.
    """
    # Check if thesis defense exists
    thesis_defense = crud.thesis_defense.get(db=db, id=defense_id)
    if not thesis_defense:
        raise HTTPException(status_code=404, detail="Thesis defense not found")

    # Get the specific jury member using defense_id and professor_id
    jury_member = crud.jury_member.get(db=db, thesis_defense_id=defense_id, professor_id=professor_id)
    if not jury_member:
        raise HTTPException(status_code=404, detail="Jury member not found for this defense and professor")

    # Ensure the jury member belongs to the correct defense (redundant if using composite key, but good for safety)
    if jury_member.thesis_defense_id != defense_id or jury_member.professor_id != professor_id:
        raise HTTPException(status_code=400, detail="Jury member does not match the provided defense or professor IDs")

    updated_jury_member = crud.jury_member.update(db=db, db_obj=jury_member, obj_in=jury_member_in)
    return updated_jury_member


@router.get("/{defense_id}/jury-suggestions", response_model=List[JurySuggestion])
def get_jury_suggestions(
    *,
    db: Session = Depends(get_db),
    defense_id: int,
    num_suggestions: int = 3,
    current_user: models.user.User = Depends(require_manager)
):
    """
    Get AI-powered jury member suggestions for a thesis defense based on domain expertise.
    """
    # Get the thesis defense
    defense = crud.thesis_defense.get(db=db, id=defense_id)
    if not defense:
        raise HTTPException(status_code=404, detail="Thesis defense not found")

    # Get available professors
    professors = crud.professor.get_multi(db=db)
    available_profs = [
        {
            "id": p.user_id,
            "name": f"{p.user.first_name} {p.user.last_name}" if p.user else f"Professor {p.user_id}",
            "specialty": p.specialty or "General"
        }
        for p in professors
    ]

    # Get thesis domain from report
    thesis_domain = "General"
    thesis_title = defense.title or "Untitled Thesis"

    if defense.report and defense.report.ai_domain:
        try:
            import json
            thesis_domain = json.loads(defense.report.ai_domain)
        except:
            thesis_domain = defense.report.ai_domain

    # Get AI suggestions
    suggestions = jury_ai.suggest_jury_members(
        thesis_title=thesis_title,
        thesis_domain=thesis_domain,
        available_professors=available_profs,
        num_suggestions=num_suggestions
    )

    return suggestions
