"""Role-based access control matrix: anonymous / student / professor / manager.

"allow" means "not 401/403" (the endpoint may still answer 200/404/422 for
functional reasons); "401" and "403" are exact expectations.
"""

import pytest

from factories import add_jury, auth, create_defense, create_report, create_user, make_pdf_bytes, upload_files

ROLES = ["anonymous", "student", "professor", "manager"]

# (method, path template, {role: expectation})
MATRIX = [
    ("GET", "/api/v1/users/me", {"anonymous": "401", "student": "allow", "professor": "allow", "manager": "allow"}),
    ("GET", "/api/v1/manager/professors", {"anonymous": "401", "student": "403", "professor": "403", "manager": "allow"}),
    ("GET", "/api/v1/manager/students", {"anonymous": "401", "student": "403", "professor": "403", "manager": "allow"}),
    ("GET", "/api/v1/manager/pending-students", {"anonymous": "401", "student": "403", "professor": "403", "manager": "allow"}),
    ("GET", "/api/v1/manager/rooms", {"anonymous": "401", "student": "403", "professor": "403", "manager": "allow"}),
    ("PATCH", "/api/v1/manager/pending-students/{student_id}/approve", {"anonymous": "401", "student": "403", "professor": "403", "manager": "allow"}),
    ("GET", "/api/v1/thesis-defenses/", {"anonymous": "401", "student": "403", "professor": "403", "manager": "allow"}),
    ("GET", "/api/v1/thesis-defenses/{defense_id}/history", {"anonymous": "401", "student": "403", "professor": "403", "manager": "allow"}),
    ("GET", "/api/v1/thesis-defenses/{defense_id}/jury-suggestions", {"anonymous": "401", "student": "403", "professor": "403", "manager": "allow"}),
    # /stats/ for the manager needs PostgreSQL (to_char) -> see test_stats_postgres below.
    ("GET", "/api/v1/stats/", {"anonymous": "401", "student": "403", "professor": "403"}),
    ("GET", "/api/v1/professors/", {"anonymous": "401", "student": "403", "professor": "allow", "manager": "allow"}),
    ("GET", "/api/v1/professors/soutenances/{defense_id}", {"anonymous": "401", "student": "403", "professor": "allow", "manager": "403"}),
    ("GET", "/api/v1/students/soutenance-requests", {"anonymous": "401", "student": "allow", "professor": "allow", "manager": "allow"}),
    ("GET", "/api/v1/students/dashboard", {"anonymous": "401", "student": "allow", "professor": "allow", "manager": "allow"}),
    # BUG-05 fix: authenticated, ownership/jury-based report access
    ("GET", "/api/v1/reports/{report_id}/file", {"anonymous": "401", "student": "allow", "professor": "allow", "manager": "allow"}),
]


def _cases():
    for method, path, expectations in MATRIX:
        for role, expected in expectations.items():
            yield pytest.param(method, path, role, expected, id=f"{method} {path} [{role}]")


@pytest.fixture
def world(db, student, professor, manager):
    pending = create_user(db, "student", is_active=False)
    defense = create_defense(db, student, status="pending")
    add_jury(db, defense, professor)
    return {
        "users": {"student": student, "professor": professor, "manager": manager},
        "ids": {"student_id": pending.id, "defense_id": defense.id, "report_id": defense.report_id},
    }


@pytest.mark.parametrize("method, path, role, expected", list(_cases()))
def test_rbac_matrix(client, world, method, path, role, expected):
    headers = {} if role == "anonymous" else auth(world["users"][role])
    response = client.request(method, path.format(**world["ids"]), headers=headers)
    if expected == "allow":
        assert response.status_code not in (401, 403), response.text
        assert response.status_code < 500, response.text
    else:
        assert response.status_code == int(expected), response.text
        assert isinstance(response.json()["detail"], str)


# ------------------------------------------------ BUG-06 (fixed): uploads
@pytest.mark.parametrize("role", ["professor", "manager"])
def test_only_students_can_submit_a_request(client, db, reports_dir, role):
    user = create_user(db, role)
    response = client.post(
        "/api/v1/students/soutenance-requests",
        headers=auth(user),
        data={"title": "Not mine", "domain": "AI"},
        files=upload_files(make_pdf_bytes()),
    )
    assert response.status_code == 403
    assert isinstance(response.json()["detail"], str)
    assert list(reports_dir.iterdir()) == []


def test_anonymous_cannot_submit_a_request(client, reports_dir):
    response = client.post(
        "/api/v1/students/soutenance-requests",
        data={"title": "x", "domain": "AI"},
        files=upload_files(make_pdf_bytes()),
    )
    assert response.status_code == 401
    assert list(reports_dir.iterdir()) == []


# ------------------------------------------------ BUG-05 (fixed): reports
def test_legacy_public_report_url_is_gone(client, db, student, reports_dir):
    report = create_report(db, student)
    assert (reports_dir / report.file_name).exists()
    assert client.get(f"/reports/{report.file_name}").status_code == 404
    assert client.get(f"/uploads/{report.file_name}").status_code == 404


def test_report_file_access_rules(client, db, student, other_student, professor, other_professor, manager):
    defense = create_defense(db, student)
    add_jury(db, defense, professor)
    url = f"/api/v1/reports/{defense.report_id}/file"

    owner = client.get(url, headers=auth(student))
    assert owner.status_code == 200
    assert owner.headers["content-type"] == "application/pdf"
    assert owner.content.startswith(b"%PDF-")

    assert client.get(url, headers=auth(professor)).status_code == 200
    assert client.get(url, headers=auth(manager)).status_code == 200
    assert client.get(url, headers=auth(other_student)).status_code == 403
    assert client.get(url, headers=auth(other_professor)).status_code == 403
    assert client.get(url).status_code == 401


def test_report_file_404s(client, db, student, manager):
    assert client.get("/api/v1/reports/999999/file", headers=auth(manager)).status_code == 404
    missing = create_report(db, student, write_file=False)
    response = client.get(f"/api/v1/reports/{missing.id}/file", headers=auth(manager))
    assert response.status_code == 404
    assert response.json()["detail"] == "Report file not found"


def test_report_with_traversal_file_name_is_not_served(client, db, student, manager, tmp_path):
    secret = tmp_path / "secret.pdf"
    secret.write_bytes(make_pdf_bytes())
    report = create_report(db, student, write_file=False)
    report.file_name = "../secret.pdf"
    db.commit()
    response = client.get(f"/api/v1/reports/{report.id}/file", headers=auth(manager))
    assert response.status_code == 404


@pytest.mark.postgres
def test_stats_postgres(client, db, manager, student):
    create_defense(db, student)
    response = client.get("/api/v1/stats/", headers=auth(manager))
    assert response.status_code == 200
    assert response.json()["total_thesis_defenses"] == 1
