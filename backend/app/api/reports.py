"""Authenticated access to uploaded report PDFs (Member 3 - BUG-05).

Replaces the former public ``StaticFiles`` mount on ``/reports`` which served
every uploaded thesis to anyone who knew (or guessed) the file name.

Access rules for ``GET /api/v1/reports/{report_id}/file``:
    - manager   -> any report
    - student   -> only reports they own (``Report.student_id``)
    - professor -> only reports of defenses where they sit on the jury
    - otherwise -> 403; unknown report or missing file -> 404
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .. import models
from ..core.pdf_validation import PDFValidationError, resolve_inside
from ..core.storage import get_reports_dir
from ..db.session import get_db
from ..dependencies import get_current_user
from ..models.user import UserRole

router = APIRouter()


def user_can_access_report(db: Session, user: models.User, report: models.Report) -> bool:
    if user.role == UserRole.manager:
        return True
    if user.role == UserRole.student:
        return report.student_id is not None and report.student_id == user.id
    if user.role == UserRole.professor:
        return (
            db.query(models.JuryMember)
            .join(models.ThesisDefense, models.ThesisDefense.id == models.JuryMember.thesis_defense_id)
            .filter(
                models.ThesisDefense.report_id == report.id,
                models.JuryMember.professor_id == user.id,
            )
            .first()
            is not None
        )
    return False


@router.get("/{report_id}/file")
def get_report_file(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    report = db.query(models.Report).filter(models.Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if not user_can_access_report(db, current_user, report):
        raise HTTPException(status_code=403, detail="You are not allowed to access this report")

    try:
        path = resolve_inside(get_reports_dir(), report.file_name)
    except PDFValidationError:
        raise HTTPException(status_code=404, detail="Report file not found")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Report file not found")

    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        filename=f"report-{report.id}.pdf",
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store"},
    )
