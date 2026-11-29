from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from datetime import date, timedelta
from pathlib import Path
import os
from uuid import uuid4
import logging
import json

from .. import schemas, models, crud
from ..core import pdf_validation
from ..core.storage import get_reports_dir
from ..services import ai
from ..db.session import get_db
from ..dependencies import require_student, require_student_only
from ..models import ThesisDefense, Report, Student

router = APIRouter()
logger = logging.getLogger(__name__)

# Kept as module attributes so tests (and teammates) can tune them.
MAX_UPLOAD_BYTES = pdf_validation.MAX_UPLOAD_BYTES  # 10MB
ALLOWED_PDF_CONTENT_TYPES = pdf_validation.ALLOWED_PDF_CONTENT_TYPES
UPLOAD_ERROR_DETAIL = "Could not save the soutenance request. Please try again."


@router.get("/ai/status")
def get_ai_status(current_user: models.user.User = Depends(require_student)):
    """Expose which AI provider and fallback are active for the current upload."""
    return ai.AI_RUNTIME_STATUS


def _promote_file(temp_path: Path, final_path: Path) -> None:
    """Atomically move the validated temp file to its final name."""
    os.replace(temp_path, final_path)


@router.post("/soutenance-requests", response_model=schemas.ThesisDefense)
async def create_soutenance_request(
    *,
    db: Session = Depends(get_db),
    title: str = Form(...),
    domain: str = Form(...),
    pdf: UploadFile = File(...),
    current_user: models.user.User = Depends(require_student_only)
):
    """
    Create a new soutenance request (thesis defense).

    Member 3 hardening (BUG-02/03/04/06):
    - only users with the ``student`` role may submit (403 otherwise);
    - the upload is streamed with a size cap (413), the declared type is
      checked (415) and the content must be a real, unencrypted PDF with at
      least one page (400);
    - the stored file name is generated from a sanitised slug, never from the
      raw title;
    - the Report and ThesisDefense rows are written in one transaction and the
      file is deleted again if anything fails after it was written.
    """
    student_id = current_user.id
    reports_dir = get_reports_dir()
    temp_path = reports_dir / f".upload-{uuid4().hex}.part"
    final_path: Optional[Path] = None

    try:
        clean_title = pdf_validation.normalize_title(title)
        pdf_validation.check_declared_type(pdf.filename, pdf.content_type)
        pdf_validation.stream_to_file(pdf.file, temp_path, max_bytes=MAX_UPLOAD_BYTES)
        pdf_validation.validate_pdf_file(temp_path)
    except pdf_validation.PDFValidationError as exc:
        temp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    except Exception:
        temp_path.unlink(missing_ok=True)
        logger.exception("Unexpected error while receiving an upload")
        raise HTTPException(status_code=500, detail=UPLOAD_ERROR_DETAIL)
    finally:
        try:
            await pdf.close()
        except Exception:
            pass

    new_filename = pdf_validation.build_report_filename(student_id, clean_title)
    final_path = reports_dir / new_filename

    try:
        _promote_file(temp_path, final_path)

        abs_path = str(final_path.resolve())
        logger.info("AI processing start - defense title=%r file=%s", clean_title, new_filename)

        # Member 1 AI pipeline (unchanged): OpenRouter with local fallbacks.
        pdf_text = ai.extract_pdf_text(abs_path)
        ai_summary = ai.summarize(clean_title, pdf_path=abs_path)
        domain_confidence = ai.classify_domain(pdf_text, domain, pdf_path=abs_path)
        ai_domain = json.dumps(domain_confidence)

        # Similarity is computed against this student's *earlier* reports only,
        # comparing the new full text with their stored summaries.
        prior_defenses = crud.thesis_defense.get_by_student(db=db, student_id=student_id)
        prior_reports = []
        for defense in prior_defenses:
            if defense.report:
                prior_reports.append({
                    'id': defense.id,
                    'title': defense.title,
                    'content': defense.report.ai_summary or defense.title
                })
        similarity_result = ai.similarity_score(clean_title, prior_reports, pdf_path=abs_path)
        ai_similarity_score = similarity_result['max_similarity'] if similarity_result else 0.0

        # One transaction for Report + ThesisDefense + Student.major.
        new_report = models.Report(
            file_name=new_filename,
            ai_summary=ai_summary,
            ai_domain=ai_domain,
            ai_similarity_score=ai_similarity_score,
            student_id=student_id,
        )
        db.add(new_report)
        db.flush()

        new_defense = models.ThesisDefense(
            title=clean_title,
            student_id=student_id,
            report_id=new_report.id,
            status="pending",
        )
        db.add(new_defense)

        student = db.query(models.Student).filter(models.Student.user_id == student_id).first()
        if student and domain:
            student.major = domain

        db.commit()
        new_defense_id = new_defense.id
    except Exception:
        db.rollback()
        temp_path.unlink(missing_ok=True)
        if final_path is not None:
            final_path.unlink(missing_ok=True)
        logger.exception("Soutenance request creation failed; uploaded file removed")
        raise HTTPException(status_code=500, detail=UPLOAD_ERROR_DETAIL)

    return crud.thesis_defense.get(db=db, id=new_defense_id)


@router.get("/soutenance-requests", response_model=List[schemas.ThesisDefense])
def get_student_requests(
    db: Session = Depends(get_db),
    current_user: models.user.User = Depends(require_student),
    skip: int = 0,
    limit: int = 100
):
    """
    Retrieve all soutenance requests for a specific student.
    """
    defenses = crud.thesis_defense.get_by_student(db=db, student_id=current_user.id, skip=skip, limit=limit)
    return defenses


@router.get("/dashboard", response_model=schemas.StudentDashboardStats)
def get_student_dashboard(
    db: Session = Depends(get_db),
    current_user: models.user.User = Depends(require_student)
):
    """
    Get dashboard statistics for a student.
    """
    defenses = crud.thesis_defense.get_by_student(db=db, student_id=current_user.id)

    today = date.today()
    upcoming_cutoff = today + timedelta(days=7)
    upcoming = [
        d
        for d in defenses
        if d.defense_date is not None and today <= d.defense_date <= upcoming_cutoff
    ]

    return schemas.StudentDashboardStats(
        total=len(defenses),
        pending=sum(1 for d in defenses if d.status == "pending"),
        accepted=sum(1 for d in defenses if d.status == "accepted"),
        refused=sum(1 for d in defenses if d.status == "refused"),
        scheduled=sum(1 for d in defenses if d.status == "scheduled"),
        evaluated=sum(1 for d in defenses if d.status == "evaluated"),
        recent_requests=defenses[:5],
        upcoming_defenses=upcoming,
    )


@router.get("/requests/{defense_id}", response_model=schemas.ThesisDefense)
def get_single_request(
    *,
    db: Session = Depends(get_db),
    defense_id: int,
    current_user: models.user.User = Depends(require_student)
):
    """
    Get details of a specific soutenance request.
    """
    defense = db.query(models.ThesisDefense).filter(models.ThesisDefense.id == defense_id).first()
    if not defense:
        raise HTTPException(status_code=404, detail="Request not found")

    # Ensure the request belongs to this student or the user is a manager/professor
    if defense.student_id != current_user.id and current_user.role in ['student']:
        raise HTTPException(status_code=403, detail="Not authorized to view this request")

    return defense
