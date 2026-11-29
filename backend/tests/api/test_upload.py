"""PDF upload endpoint: POST /api/v1/students/soutenance-requests (BUG-02/03/04 fixed)."""

import json
import re

import pytest

from app.api import student as student_api
from factories import (
    PNG_BYTES,
    auth,
    make_encrypted_pdf_bytes,
    make_garbage_pdf_bytes,
    make_pdf_bytes,
    make_truncated_pdf_bytes,
    make_zero_page_pdf_bytes,
    upload_files,
)

URL = "/api/v1/students/soutenance-requests"
FILENAME_RE = r"^report_student_{sid}_[A-Za-z0-9_-]+_[0-9a-f]{{12}}\.pdf$"


def _submit(client, user, content=None, *, title="Détection d'intrusion IoT", domain="AI",
            filename="rapport.pdf", content_type="application/pdf"):
    return client.post(
        URL,
        headers=auth(user),
        data={"title": title, "domain": domain},
        files=upload_files(make_pdf_bytes() if content is None else content, filename, content_type),
    )


def _stored_files(reports_dir):
    return sorted(p.name for p in reports_dir.iterdir())


# ------------------------------------------------------------------ happy path
def test_valid_upload_creates_report_defense_and_file(client, db, student, reports_dir):
    from app import models

    response = _submit(client, student, domain="Security")
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "pending"
    assert body["title"] == "Détection d'intrusion IoT"
    assert body["student"]["user"]["id"] == student.id
    report = body["report"]
    assert re.match(FILENAME_RE.format(sid=student.id), report["file_name"])
    assert report["file_name"].startswith(f"report_student_{student.id}_Detection_dintrusion_IoT_")

    # deterministic AI fallbacks (OpenRouter + embeddings stubbed)
    assert report["ai_summary"] and "intrusion detection" in report["ai_summary"]
    assert json.loads(report["ai_domain"]) == {"Security": 0.85, "Other": 0.15}
    assert report["ai_similarity_score"] == 0.0  # first report: nothing to compare with

    assert _stored_files(reports_dir) == [report["file_name"]]
    assert (reports_dir / report["file_name"]).read_bytes() == make_pdf_bytes()

    db.expire_all()
    assert db.query(models.Report).count() == 1
    assert db.query(models.ThesisDefense).count() == 1
    assert db.get(models.Student, student.id).major == "Security"


def test_second_upload_gets_jaccard_similarity_against_previous_summary(client, student):
    first = _submit(client, student, title="Version 1")
    second = _submit(client, student, title="Version 2")
    assert first.status_code == second.status_code == 200
    score = second.json()["report"]["ai_similarity_score"]
    # same text vs. stored extractive summary -> high but not perfect overlap (0.69 locally)
    assert 0.3 < score <= 1.0


def test_similarity_is_scoped_to_the_same_student(client, student, other_student):
    assert _submit(client, other_student).status_code == 200
    response = _submit(client, student)
    assert response.json()["report"]["ai_similarity_score"] == 0.0


def test_uploaded_report_is_listed_for_its_owner_only(client, student, other_student):
    assert _submit(client, student).status_code == 200
    mine = client.get(URL, headers=auth(student)).json()
    theirs = client.get(URL, headers=auth(other_student)).json()
    assert len(mine) == 1 and theirs == []


# ------------------------------------------------------- 415: declared type
@pytest.mark.parametrize(
    "filename, content_type",
    [("rapport.txt", "text/plain"), ("rapport.docx", "application/pdf"), ("rapport.pdf", "text/plain"), ("rapport.pdf", "image/png")],
)
def test_wrong_extension_or_mime_is_415(client, student, reports_dir, filename, content_type):
    response = _submit(client, student, filename=filename, content_type=content_type)
    assert response.status_code == 415
    assert isinstance(response.json()["detail"], str)
    assert _stored_files(reports_dir) == []


# ------------------------------------------------------------ 413: size
def test_oversized_upload_is_413_with_real_limit(client, student, reports_dir):
    big = b"%PDF-1.4\n" + b"0" * student_api.MAX_UPLOAD_BYTES
    response = _submit(client, student, big)
    assert response.status_code == 413
    assert "10 MB" in response.json()["detail"]
    assert _stored_files(reports_dir) == []


def test_size_limit_is_configurable(client, student, reports_dir, monkeypatch):
    monkeypatch.setattr(student_api, "MAX_UPLOAD_BYTES", 512)
    response = _submit(client, student)  # valid PDF, ~1 KB
    assert response.status_code == 413
    assert _stored_files(reports_dir) == []


# ------------------------------------------------------ 400: bad content
@pytest.mark.parametrize(
    "content",
    [b"", PNG_BYTES, b"hello, I am a text file", make_truncated_pdf_bytes(), make_garbage_pdf_bytes(),
     make_encrypted_pdf_bytes(), make_zero_page_pdf_bytes()],
    ids=["empty", "png-renamed", "text-renamed", "truncated", "garbage", "encrypted", "zero-pages"],
)
def test_invalid_pdf_content_is_400_and_nothing_is_kept(client, db, student, reports_dir, content):
    from app import models

    response = _submit(client, student, content)
    assert response.status_code == 400, response.text
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    assert str(reports_dir) not in detail
    assert _stored_files(reports_dir) == []
    db.expire_all()
    assert db.query(models.Report).count() == 0


# --------------------------------------------- BUG-03: safe file names / titles
@pytest.mark.parametrize(
    "title",
    ["../../../../etc/passwd", "a/b/c", "C:\\Windows\\system32", "<img src=x onerror=alert(1)>", "x" * 300],
)
def test_hostile_titles_produce_safe_file_names(client, student, reports_dir, title):
    response = _submit(client, student, title=title)
    assert response.status_code == 200, response.text
    file_name = response.json()["report"]["file_name"]
    assert re.match(FILENAME_RE.format(sid=student.id), file_name)
    assert len(file_name) < 120
    assert _stored_files(reports_dir) == [file_name]
    assert response.json()["title"] == title  # the title itself is stored unchanged


def test_title_longer_than_column_is_400_not_500(client, student, reports_dir):
    response = _submit(client, student, title="x" * 400)
    assert response.status_code == 400
    assert "Title" in response.json()["detail"]
    assert _stored_files(reports_dir) == []


def test_blank_title_is_400(client, student):
    response = _submit(client, student, title="    ")
    assert response.status_code == 400


# ------------------------------------------- BUG-04: cleanup on failure
def test_database_failure_removes_the_file_and_rows(client, db, student, reports_dir, monkeypatch):
    from sqlalchemy.orm import Session

    from app import models

    def failing_commit(self):
        raise RuntimeError("simulated database outage")

    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", failing_commit)
        response = _submit(client, student)

    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail == student_api.UPLOAD_ERROR_DETAIL
    assert "simulated" not in detail and str(reports_dir) not in detail
    assert _stored_files(reports_dir) == []
    db.expire_all()
    assert db.query(models.Report).count() == 0
    assert db.query(models.ThesisDefense).count() == 0


def test_file_move_failure_cleans_temp_file(client, student, reports_dir, monkeypatch):
    def failing_promote(temp_path, final_path):
        raise OSError(f"disk full while writing {final_path}")

    monkeypatch.setattr(student_api, "_promote_file", failing_promote)
    response = _submit(client, student)
    assert response.status_code == 500
    assert str(reports_dir) not in response.json()["detail"]
    assert _stored_files(reports_dir) == []


# ------------------------------------------------------ ownership checks
def test_student_cannot_read_another_students_request(client, student, other_student):
    created = _submit(client, student).json()
    response = client.get(f"/api/v1/students/requests/{created['id']}", headers=auth(other_student))
    assert response.status_code == 403
    assert client.get(f"/api/v1/students/requests/{created['id']}", headers=auth(student)).status_code == 200
