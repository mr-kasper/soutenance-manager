"""Professor endpoints: detail, report download, evaluation, notifications.

BUG-07 (route shadowing / missing route), BUG-08 (evaluation bypasses the state
machine) and the notification serialisation defect are strict xfail.
"""

import pytest

from app import models
from factories import add_jury, auth, create_defense, create_notification, make_pdf_bytes

PROF = "/api/v1/professors"


@pytest.fixture
def assigned(db, student, professor):
    defense = create_defense(db, student, status="scheduled", title="Smart grid forecasting")
    add_jury(db, defense, professor, role="president")
    return defense


# --------------------------------------------------------------- detail
def test_assigned_professor_sees_defense_detail(client, assigned, professor, student):
    response = client.get(f"{PROF}/soutenances/{assigned.id}", headers=auth(professor))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "Smart grid forecasting"
    assert body["juryRole"] == "president"
    assert body["studentEmail"] == student.email
    assert body["studentName"] == f"{student.first_name} {student.last_name}"


def test_unassigned_professor_gets_403(client, assigned, other_professor):
    assert client.get(f"{PROF}/soutenances/{assigned.id}", headers=auth(other_professor)).status_code == 403


# ------------------------------------------------------------- download
def test_download_report_for_jury_member(client, assigned, professor):
    response = client.get(f"{PROF}/soutenances/{assigned.id}/report/download", headers=auth(professor))
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content == make_pdf_bytes()


def test_download_report_forbidden_for_other_professor(client, assigned, other_professor):
    response = client.get(f"{PROF}/soutenances/{assigned.id}/report/download", headers=auth(other_professor))
    assert response.status_code == 403


def test_download_missing_file_does_not_leak_paths(client, db, assigned, professor, reports_dir):
    report = db.get(models.Report, assigned.report_id)
    (reports_dir / report.file_name).unlink()
    response = client.get(f"{PROF}/soutenances/{assigned.id}/report/download", headers=auth(professor))
    assert response.status_code == 404
    assert str(reports_dir) not in response.json()["detail"]
    assert report.file_name not in response.json()["detail"]


# ----------------------------------------------------------- evaluation
def test_jury_member_submits_then_updates_evaluation(client, db, assigned, professor):
    url = f"{PROF}/soutenances/{assigned.id}/evaluation"
    first = client.post(url, json={"score": 15.5, "comments": "Très bon travail, méthodologie claire."}, headers=auth(professor))
    assert first.status_code == 200, first.text
    assert first.json()["success"] is True
    assert first.json()["evaluation"]["score"] == 15.5

    second = client.post(url, json={"score": 16, "comments": "Note revue après délibération."}, headers=auth(professor))
    assert second.status_code == 200
    assert "mise à jour" in second.json()["message"]

    db.expire_all()
    evaluations = db.query(models.ProfessorEvaluation).filter_by(thesis_defense_id=assigned.id).all()
    assert len(evaluations) == 1 and evaluations[0].score == 16
    assert db.get(models.ThesisDefense, assigned.id).status == "evaluated"


@pytest.mark.parametrize("score", [-1, 20.5, 100])
def test_score_outside_0_20_is_422(client, assigned, professor, score):
    response = client.post(
        f"{PROF}/soutenances/{assigned.id}/evaluation",
        json={"score": score, "comments": "Commentaire suffisant"},
        headers=auth(professor),
    )
    assert response.status_code == 422


def test_non_jury_professor_cannot_evaluate(client, assigned, other_professor):
    response = client.post(
        f"{PROF}/soutenances/{assigned.id}/evaluation",
        json={"score": 12, "comments": "Je ne suis pas dans le jury"},
        headers=auth(other_professor),
    )
    assert response.status_code == 403


def test_students_cannot_evaluate(client, assigned, student):
    response = client.post(
        f"{PROF}/soutenances/{assigned.id}/evaluation",
        json={"score": 20, "comments": "Auto-évaluation"},
        headers=auth(student),
    )
    assert response.status_code == 403


@pytest.mark.parametrize("status", ["pending", "accepted"])
@pytest.mark.xfail(strict=True, reason="BUG-08: evaluation jumps to 'evaluated' from any state")
def test_evaluation_requires_a_scheduled_defense(client, db, student, professor, status):
    defense = create_defense(db, student, status=status)
    add_jury(db, defense, professor)
    response = client.post(
        f"{PROF}/soutenances/{defense.id}/evaluation",
        json={"score": 14, "comments": "Évaluation prématurée"},
        headers=auth(professor),
    )
    assert response.status_code in (400, 409)


@pytest.mark.xfail(strict=True, reason="BUG-08: evaluation changes the status without a history row")
def test_evaluation_is_recorded_in_decision_history(client, db, assigned, professor):
    client.post(
        f"{PROF}/soutenances/{assigned.id}/evaluation",
        json={"score": 14, "comments": "Bonne présentation orale"},
        headers=auth(professor),
    )
    db.expire_all()
    rows = db.query(models.DefenseDecisionHistory).filter_by(thesis_defense_id=assigned.id).all()
    assert any(row.new_status == "evaluated" for row in rows)


# ------------------------------------------------ BUG-07: route shadowing
def test_assigned_soutenances_list_comes_from_the_database(client, assigned, professor, student):
    """BUG-07 fixed: the static route is no longer captured by /{professor_id}."""
    response = client.get(f"{PROF}/assigned-soutenances", headers=auth(professor))
    assert response.status_code == 200, response.text
    items = response.json()
    assert [item["id"] for item in items] == [assigned.id]
    item = items[0]
    assert item["title"] == "Smart grid forecasting"
    assert item["juryRole"] == "president"
    assert item["status"] == "scheduled"
    assert item["studentEmail"] == student.email


def test_assigned_soutenances_are_scoped_to_the_logged_in_professor(client, db, assigned, student, other_professor):
    other_defense = create_defense(db, student, status="accepted", title="Other jury")
    add_jury(db, other_defense, other_professor, role="member")
    mine = client.get(f"{PROF}/assigned-soutenances", headers=auth(other_professor)).json()
    assert [item["title"] for item in mine] == ["Other jury"]


def test_assigned_soutenances_without_student_major_still_load(client, db, professor):
    from factories import create_user

    no_major = create_user(db, "student", major=None)
    defense = create_defense(db, no_major, status="scheduled")
    add_jury(db, defense, professor)
    response = client.get(f"{PROF}/assigned-soutenances", headers=auth(professor))
    assert response.status_code == 200
    assert response.json()[0]["domain"] == "Non spécifié"


def test_assigned_soutenances_rbac(client, db, assigned):
    from factories import create_user

    student_user = create_user(db, "student")
    manager_user = create_user(db, "manager")
    assert client.get(f"{PROF}/assigned-soutenances").status_code == 401
    assert client.get(f"{PROF}/assigned-soutenances", headers=auth(student_user)).status_code == 403
    # require_professor is a minimum-role guard: a manager passes it but sits on no jury
    manager_view = client.get(f"{PROF}/assigned-soutenances", headers=auth(manager_user))
    assert manager_view.status_code == 200 and manager_view.json() == []


def test_professor_by_id_route_still_works(client, professor):
    response = client.get(f"{PROF}/{professor.id}", headers=auth(professor))
    assert response.status_code == 200
    assert response.json()["user_id"] == professor.id


def test_frontend_trailing_slash_urls_are_redirected(client, professor):
    """The frontend calls '/assigned-soutenances/'; Starlette answers 307 to the
    slash-less path, which then hits /{professor_id}."""
    response = client.get(f"{PROF}/assigned-soutenances/", headers=auth(professor), follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"].endswith("/api/v1/professors/assigned-soutenances")


@pytest.mark.xfail(strict=True, reason="BUG-07: frontend calls GET /professors/evaluations/ which does not exist")
def test_professor_evaluations_route_exists(client, professor):
    response = client.get(f"{PROF}/evaluations/", headers=auth(professor))
    assert response.status_code == 200


@pytest.mark.xfail(strict=True, reason="NEW-01: NotificationSchema.creation_date is str but the model returns datetime (500)")
def test_list_notifications(client, db, professor):
    create_notification(db, professor)
    response = client.get(f"{PROF}/notifications", headers=auth(professor))
    assert response.status_code == 200
    assert len(response.json()) == 1


# --------------------------------------------------------- notifications
@pytest.mark.xfail(strict=True, reason="NEW-01: NotificationSchema.creation_date is str but the model returns datetime (500)")
def test_mark_own_notification_as_read(client, db, professor):
    notification = create_notification(db, professor)
    response = client.patch(f"{PROF}/notifications/{notification.id}/read", headers=auth(professor))
    assert response.status_code == 200
    assert response.json()["notification"]["is_read"] is True


def test_cannot_mark_someone_elses_notification(client, db, professor, other_professor):
    notification = create_notification(db, professor)
    response = client.patch(f"{PROF}/notifications/{notification.id}/read", headers=auth(other_professor))
    assert response.status_code == 403


def test_unknown_notification_is_404(client, professor):
    assert client.patch(f"{PROF}/notifications/999999/read", headers=auth(professor)).status_code == 404
