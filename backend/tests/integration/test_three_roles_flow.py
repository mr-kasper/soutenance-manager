"""End-to-end API journey across the three roles: student -> manager -> professor.

Everything goes through HTTP (no factory shortcuts) except the bootstrap
manager account, which has no public creation endpoint.
"""

import pytest

from factories import create_user, login, make_pdf_bytes, next_weekday, upload_files

pytestmark = pytest.mark.integration


def _bearer(client, email, password):
    response = login(client, email, password)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_student_manager_professor_journey(client, db, reports_dir):
    manager = create_user(db, "manager", email="responsable@example.com")
    mgr = _bearer(client, manager.email, manager.plain_password)

    # 1. Student registers, manager approves the account ------------------
    registration = {
        "first_name": "Yassine", "last_name": "El Idrissi", "cni": "EE998877", "cne": "R140000002",
        "email": "yassine@example.com", "phone": "0677777777", "password": "Etud!ant2026",
    }
    assert client.post("/api/v1/auth/register/student", json=registration).status_code == 201
    pending = client.get("/api/v1/manager/pending-students", headers=mgr).json()
    student_id = next(u["id"] for u in pending if u["email"] == registration["email"])
    assert client.patch(f"/api/v1/manager/pending-students/{student_id}/approve", headers=mgr).status_code == 200
    stu = _bearer(client, registration["email"], registration["password"])

    # 2. Student submits a soutenance request with a real PDF --------------
    pdf = make_pdf_bytes()
    created = client.post(
        "/api/v1/students/soutenance-requests",
        headers=stu,
        data={"title": "Détection d'intrusion par apprentissage automatique", "domain": "Security"},
        files=upload_files(pdf),
    )
    assert created.status_code == 200, created.text
    defense = created.json()
    defense_id, report_id = defense["id"], defense["report"]["id"]
    assert defense["status"] == "pending"
    assert defense["report"]["ai_summary"]

    # 3. Manager reviews, creates a professor, builds the jury, schedules --
    all_defenses = client.get("/api/v1/thesis-defenses/", headers=mgr).json()
    assert [d["id"] for d in all_defenses] == [defense_id]
    assert client.patch(f"/api/v1/thesis-defenses/{defense_id}", json={"status": "accepted"}, headers=mgr).status_code == 200

    professor_payload = {
        "first_name": "Karim", "last_name": "Tazi", "email": "karim.tazi@example.com",
        "phone": "0600000001", "password": "Pr0f!2026", "specialty": "Security",
    }
    professor = client.post("/api/v1/manager/professors", json=professor_payload, headers=mgr)
    assert professor.status_code == 201
    professor_id = professor.json()["id"]

    suggestions = client.get(f"/api/v1/thesis-defenses/{defense_id}/jury-suggestions", headers=mgr)
    assert suggestions.status_code == 200
    assert professor_id in {s["professor_id"] for s in suggestions.json()}

    jury = client.post(
        f"/api/v1/thesis-defenses/{defense_id}/jury",
        json={"thesis_defense_id": defense_id, "professor_id": professor_id, "role": "president"},
        headers=mgr,
    )
    assert jury.status_code == 200

    room = client.post("/api/v1/manager/rooms", json={"name": "Salle B12", "capacity": 30}, headers=mgr).json()
    schedule = {
        "status": "scheduled",
        "defense_date": next_weekday().isoformat(),
        "defense_time": "10:30:00",
        "room_id": room["id"],
    }
    scheduled = client.patch(f"/api/v1/thesis-defenses/{defense_id}", json=schedule, headers=mgr)
    assert scheduled.status_code == 200, scheduled.text
    assert scheduled.json()["status"] == "scheduled"

    # 4. Professor reads the file and evaluates -----------------------------
    prof = _bearer(client, professor_payload["email"], professor_payload["password"])
    detail = client.get(f"/api/v1/professors/soutenances/{defense_id}", headers=prof)
    assert detail.status_code == 200
    assert detail.json()["juryRole"] == "president"

    file_response = client.get(f"/api/v1/reports/{report_id}/file", headers=prof)
    assert file_response.status_code == 200 and file_response.content == pdf
    legacy_download = client.get(f"/api/v1/professors/soutenances/{defense_id}/report/download", headers=prof)
    assert legacy_download.status_code == 200 and legacy_download.content == pdf

    evaluation = client.post(
        f"/api/v1/professors/soutenances/{defense_id}/evaluation",
        json={"score": 17, "comments": "Travail rigoureux et bien présenté."},
        headers=prof,
    )
    assert evaluation.status_code == 200

    # 5. Student sees the outcome; history is auditable --------------------
    mine = client.get("/api/v1/students/soutenance-requests", headers=stu).json()
    assert [(d["id"], d["status"]) for d in mine] == [(defense_id, "evaluated")]
    dashboard = client.get("/api/v1/students/dashboard", headers=stu).json()
    assert dashboard["total"] == 1 and dashboard["evaluated"] == 1
    assert client.get(f"/api/v1/reports/{report_id}/file", headers=stu).status_code == 200

    history = client.get(f"/api/v1/thesis-defenses/{defense_id}/history", headers=mgr).json()
    assert {h["action"] for h in history} >= {"status_updated", "scheduled"}

    # 6. Isolation checks ---------------------------------------------------
    file_name = defense["report"]["file_name"]
    assert (reports_dir / file_name).exists()
    assert client.get(f"/reports/{file_name}").status_code == 404  # BUG-05 fixed
    assert client.get(f"/api/v1/reports/{report_id}/file").status_code == 401
    intruder = create_user(db, "student")
    intruder_headers = _bearer(client, intruder.email, intruder.plain_password)
    assert client.get(f"/api/v1/reports/{report_id}/file", headers=intruder_headers).status_code == 403
    assert client.get(f"/api/v1/students/requests/{defense_id}", headers=intruder_headers).status_code == 403
