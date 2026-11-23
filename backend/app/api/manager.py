from typing import List
import json
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from .. import schemas, crud, models
from ..db.session import get_db
from ..dependencies import require_manager
from ..models.user import User
from ..schemas.professor import ProfessorCreateData

router = APIRouter()


class DomainValidation(BaseModel):
    domain: str

@router.get("/professors", response_model=List[schemas.Professor], dependencies=[Depends(require_manager)])
def get_all_professors(
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 100
):
    """
    Retrieve all professors.
    Accessible only by managers.
    """
    professors = crud.professor.get_multi(db, skip=skip, limit=limit)
    return professors

@router.get("/students", response_model=List[schemas.Student], dependencies=[Depends(require_manager)])
def get_all_students(
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 100
):
    """
    Retrieve all students.
    Accessible only by managers.
    """
    from ..crud import crud_student
    students = crud_student.get_multi(db, skip=skip, limit=limit)
    return students

@router.post("/professors", response_model=schemas.user.User, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_manager)])
def add_professor(
    *,
    db: Session = Depends(get_db),
    professor_in: ProfessorCreateData
):
    """
    Add a new professor to the system.
    Accessible only by managers.
    """
    # Check if a user with this email already exists
    if crud.crud_user.get_user_by_email(db, email=professor_in.email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )

    professor_user = crud.professor.create_with_user(db=db, obj_in=professor_in)
    return professor_user

@router.get("/pending-students", response_model=List[schemas.user.User], dependencies=[Depends(require_manager)])
def get_pending_students(db: Session = Depends(get_db)):
    """
    Get all pending student registration requests.
    Accessible only by managers.
    """
    return crud.crud_user.get_pending_students(db)

@router.patch("/pending-students/{user_id}/approve", response_model=schemas.user.User, dependencies=[Depends(require_manager)])
def approve_student_registration(user_id: int, db: Session = Depends(get_db)):
    """
    Approve a student registration request.
    Accessible only by managers.
    """
    user = crud.crud_user.get_user_by_id(db, user_id=user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User is already active")

    return crud.crud_user.activate_user(db, user=user)

@router.delete("/pending-students/{user_id}/reject", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_manager)])
def reject_student_registration(user_id: int, db: Session = Depends(get_db)):
    """
    Reject a student registration request.
    Accessible only by managers.
    """
    user = crud.crud_user.get_user_by_id(db, user_id=user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot reject an active user")

    crud.crud_user.delete_user(db, user=user)
    return {"message": "User registration rejected and deleted."}


@router.get("/rooms", response_model=List[schemas.Room], dependencies=[Depends(require_manager)])
def get_rooms(db: Session = Depends(get_db)):
    return db.query(models.Room).order_by(models.Room.name.asc()).all()


@router.post("/rooms", response_model=schemas.Room, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_manager)])
def create_room(*, db: Session = Depends(get_db), room_in: schemas.RoomCreate):
    existing = db.query(models.Room).filter(models.Room.name == room_in.name).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Room name already exists")

    room = models.Room(**room_in.model_dump())
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.patch("/rooms/{room_id}", response_model=schemas.Room, dependencies=[Depends(require_manager)])
def update_room(*, db: Session = Depends(get_db), room_id: int, room_in: schemas.RoomUpdate):
    room = db.query(models.Room).filter(models.Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found")

    update_data = room_in.model_dump(exclude_unset=True)
    if "name" in update_data:
        duplicate = (
            db.query(models.Room)
            .filter(models.Room.id != room_id, models.Room.name == update_data["name"])
            .first()
        )
        if duplicate:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Room name already exists")

    for field, value in update_data.items():
        setattr(room, field, value)
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.get(
    "/professors/{professor_id}/availabilities",
    response_model=List[schemas.ProfessorAvailability],
    dependencies=[Depends(require_manager)],
)
def get_professor_availabilities(*, db: Session = Depends(get_db), professor_id: int):
    professor = crud.professor.get(db=db, id=professor_id)
    if not professor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Professor not found")

    return (
        db.query(models.ProfessorAvailability)
        .filter(models.ProfessorAvailability.professor_id == professor_id)
        .order_by(models.ProfessorAvailability.day_of_week.asc(), models.ProfessorAvailability.start_time.asc())
        .all()
    )


@router.post(
    "/professors/{professor_id}/availabilities",
    response_model=schemas.ProfessorAvailability,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_manager)],
)
def create_professor_availability(
    *,
    db: Session = Depends(get_db),
    professor_id: int,
    availability_in: schemas.ProfessorAvailabilityCreate,
):
    professor = crud.professor.get(db=db, id=professor_id)
    if not professor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Professor not found")
    if availability_in.professor_id != professor_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Professor ID in path and body must match")
    if availability_in.start_time >= availability_in.end_time:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="start_time must be before end_time")

    availability = models.ProfessorAvailability(**availability_in.model_dump())
    db.add(availability)
    db.commit()
    db.refresh(availability)
    return availability


@router.delete(
    "/professors/{professor_id}/availabilities/{availability_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_manager)],
)
def delete_professor_availability(*, db: Session = Depends(get_db), professor_id: int, availability_id: int):
    availability = (
        db.query(models.ProfessorAvailability)
        .filter(
            models.ProfessorAvailability.id == availability_id,
            models.ProfessorAvailability.professor_id == professor_id,
        )
        .first()
    )
    if not availability:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Availability not found")

    db.delete(availability)
    db.commit()
    return None


@router.patch(
    "/reports/{report_id}/domain",
    dependencies=[Depends(require_manager)],
)
def validate_report_domain(report_id: int, validation: DomainValidation, db: Session = Depends(get_db)):
    """Allow a manager to confirm or correct an AI-generated domain."""
    report = crud.report.get(db=db, id=report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    allowed_domains = {"Web", "AI", "IoT", "Mobile", "Security", "Data Science", "Other"}
    if validation.domain not in allowed_domains:
        raise HTTPException(status_code=400, detail="Invalid domain")

    report.ai_domain = json.dumps({validation.domain: 1.0})
    db.commit()
    db.refresh(report)
    return {"report_id": report.id, "domain": validation.domain, "validated": True}
