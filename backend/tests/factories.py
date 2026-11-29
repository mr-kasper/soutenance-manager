"""Database factories and auth helpers for API/integration tests.

E-mails use ``example.com`` on purpose: ``email-validator`` (behind Pydantic's
``EmailStr``) rejects special-use TLDs such as ``.local`` or ``.test``.
"""

from __future__ import annotations

import itertools
import os
from datetime import date, time, timedelta
from pathlib import Path
from typing import Optional

from app import models
from app.core.security import create_access_token, get_password_hash
from app.models.user import UserRole

from pdf_factory import (  # noqa: F401  (re-exported for test modules)
    PNG_BYTES,
    make_encrypted_pdf_bytes,
    make_garbage_pdf_bytes,
    make_pdf_bytes,
    make_truncated_pdf_bytes,
    make_zero_page_pdf_bytes,
)

DEFAULT_PASSWORD = "Str0ng!Passw0rd"
_sequence = itertools.count(1)


def next_id() -> int:
    return next(_sequence)


def create_user(
    db,
    role: str = "student",
    *,
    email: Optional[str] = None,
    password: str = DEFAULT_PASSWORD,
    is_active: bool = True,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    specialty: str = "Artificial Intelligence",
    major: Optional[str] = "AI",
) -> models.User:
    n = next_id()
    user = models.User(
        email=email or f"{role}{n}@example.com",
        hashed_password=get_password_hash(password),
        first_name=first_name or role.capitalize(),
        last_name=last_name or f"Test{n}",
        role=UserRole(role),
        is_active=is_active,
        cni=f"CN{n:06d}",
        phone="0600000000",
    )
    db.add(user)
    db.flush()
    if role == "student":
        db.add(models.Student(user_id=user.id, cne=f"CNE{n:06d}", major=major))
    elif role == "professor":
        db.add(models.Professor(user_id=user.id, specialty=specialty))
    elif role == "manager":
        db.add(models.Manager(user_id=user.id))
    db.commit()
    db.refresh(user)
    user.plain_password = password  # convenience only, not persisted
    return user


def token_for(user: models.User) -> str:
    return create_access_token({"sub": user.email, "role": user.role.value, "id": user.id})


def auth(user: models.User) -> dict:
    return {"Authorization": f"Bearer {token_for(user)}"}


def login(client, email: str, password: str):
    return client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )


def create_room(db, name: Optional[str] = None, *, is_active: bool = True) -> models.Room:
    room = models.Room(name=name or f"Salle {next_id()}", location="Bloc A", capacity=40, is_active=is_active)
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


def create_report(
    db,
    student: models.User,
    *,
    content: Optional[bytes] = None,
    write_file: bool = True,
    summary: str = "Existing summary of an earlier report about web development.",
) -> models.Report:
    file_name = f"report_student_{student.id}_fixture_{next_id():012d}.pdf"
    if write_file:
        directory = Path(os.environ["REPORTS_DIR"])
        directory.mkdir(parents=True, exist_ok=True)
        (directory / file_name).write_bytes(content or make_pdf_bytes())
    report = models.Report(
        file_name=file_name,
        ai_summary=summary,
        ai_domain='{"AI": 0.85, "Other": 0.15}',
        ai_similarity_score=0.0,
        student_id=student.id,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def create_defense(
    db,
    student: models.User,
    *,
    status: str = "pending",
    title: Optional[str] = None,
    report: Optional[models.Report] = None,
    with_report: bool = True,
    defense_date: Optional[date] = None,
    defense_time: Optional[time] = None,
    room: Optional[models.Room] = None,
) -> models.ThesisDefense:
    if report is None and with_report:
        report = create_report(db, student)
    defense = models.ThesisDefense(
        title=title or f"Thesis {next_id()}",
        student_id=student.id,
        status=status,
        report_id=report.id if report else None,
        defense_date=defense_date,
        defense_time=defense_time,
        room_id=room.id if room else None,
    )
    db.add(defense)
    db.commit()
    db.refresh(defense)
    return defense


def add_jury(db, defense: models.ThesisDefense, professor: models.User, role: str = "president") -> models.JuryMember:
    member = models.JuryMember(
        thesis_defense_id=defense.id,
        professor_id=professor.id,
        role=models.JuryRole(role),
    )
    db.add(member)
    db.commit()
    return member


def create_notification(db, user: models.User, *, title: str = "Info", message: str = "Hello") -> models.Notification:
    notification = models.Notification(user_id=user.id, title=title, message=message, is_read=False)
    db.add(notification)
    db.commit()
    db.refresh(notification)
    return notification


def next_weekday(start: Optional[date] = None, weekday: int = 1) -> date:
    """Next given weekday (0=Monday) strictly after ``start`` (default: today)."""
    start = start or date.today()
    delta = (weekday - start.weekday()) % 7 or 7
    return start + timedelta(days=delta)


def upload_files(content: bytes, filename: str = "rapport.pdf", content_type: str = "application/pdf") -> dict:
    return {"pdf": (filename, content, content_type)}
