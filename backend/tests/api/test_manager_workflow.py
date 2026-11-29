"""Manager workflow (Member 2 code, not modified): approvals, rooms, professors,
availabilities, decisions, scheduling, jury, history.

Defects are recorded as strict xfail: BUG-08 (state-machine bypass) and BUG-09
(no notifications). When a teammate fixes one, its test XPASSes and the suite
fails on purpose -> remove the marker.
"""

from datetime import time

import pytest

from app import models
from factories import add_jury, auth, create_defense, create_room, create_user, next_weekday

TD = "/api/v1/thesis-defenses"
MGR = "/api/v1/manager"


def _history(db, defense_id):
    db.expire_all()
    return (
        db.query(models.DefenseDecisionHistory)
        .filter_by(thesis_defense_id=defense_id)
        .order_by(models.DefenseDecisionHistory.id)
        .all()
    )


def _schedule_payload(room, *, hour=10):
    return {"status": "scheduled", "defense_date": next_weekday().isoformat(), "defense_time": f"{hour:02d}:00:00", "room_id": room.id}


# ------------------------------------------------------- student approvals
def test_manager_approves_pending_student(client, db, manager):
    pending = create_user(db, "student", is_active=False)
    listed = client.get(f"{MGR}/pending-students", headers=auth(manager)).json()
    assert [u["id"] for u in listed] == [pending.id]

    response = client.patch(f"{MGR}/pending-students/{pending.id}/approve", headers=auth(manager))
    assert response.status_code == 200
    assert response.json()["is_active"] is True
    assert client.patch(f"{MGR}/pending-students/{pending.id}/approve", headers=auth(manager)).status_code == 400
    assert client.get(f"{MGR}/pending-students", headers=auth(manager)).json() == []


def test_manager_rejects_pending_student(client, db, manager, student):
    pending = create_user(db, "student", is_active=False)
    assert client.delete(f"{MGR}/pending-students/{pending.id}/reject", headers=auth(manager)).status_code == 204
    db.expire_all()
    assert db.get(models.User, pending.id) is None
    # active accounts cannot be "rejected"
    assert client.delete(f"{MGR}/pending-students/{student.id}/reject", headers=auth(manager)).status_code == 400
    assert client.patch(f"{MGR}/pending-students/999999/approve", headers=auth(manager)).status_code == 404


# ------------------------------------------------------------- professors
def test_manager_adds_professor_who_can_log_in(client, manager):
    payload = {
        "first_name": "Nadia", "last_name": "Bennani", "email": "nadia.bennani@example.com",
        "phone": "0611111111", "password": "Pr0f!Passw0rd", "specialty": "Cyber Security",
    }
    response = client.post(f"{MGR}/professors", json=payload, headers=auth(manager))
    assert response.status_code == 201
    assert response.json()["role"] == "professor" and response.json()["is_active"] is True
    assert client.post(f"{MGR}/professors", json=payload, headers=auth(manager)).status_code == 409

    login = client.post("/api/v1/auth/login", data={"username": payload["email"], "password": payload["password"]})
    assert login.status_code == 200


# -------------------------------------------------- rooms & availabilities
def test_rooms_crud_and_uniqueness(client, manager):
    created = client.post(f"{MGR}/rooms", json={"name": "Amphi A", "capacity": 120}, headers=auth(manager))
    assert created.status_code == 201
    room_id = created.json()["id"]
    assert client.post(f"{MGR}/rooms", json={"name": "Amphi A"}, headers=auth(manager)).status_code == 409
    updated = client.patch(f"{MGR}/rooms/{room_id}", json={"is_active": False}, headers=auth(manager))
    assert updated.status_code == 200 and updated.json()["is_active"] is False
    assert client.patch(f"{MGR}/rooms/999999", json={"name": "x"}, headers=auth(manager)).status_code == 404


def test_professor_availability_rules(client, manager, professor):
    url = f"{MGR}/professors/{professor.id}/availabilities"
    ok = {"professor_id": professor.id, "day_of_week": "tuesday", "start_time": "09:00:00", "end_time": "12:00:00"}
    created = client.post(url, json=ok, headers=auth(manager))
    assert created.status_code == 201
    assert client.post(url, json={**ok, "start_time": "13:00:00", "end_time": "12:00:00"}, headers=auth(manager)).status_code == 400
    assert client.post(url, json={**ok, "professor_id": professor.id + 1000}, headers=auth(manager)).status_code == 400
    assert len(client.get(url, headers=auth(manager)).json()) == 1
    deleted = client.delete(f"{url}/{created.json()['id']}", headers=auth(manager))
    assert deleted.status_code == 204


# ------------------------------------------------ decisions & transitions
def test_accept_records_history(client, db, manager, student):
    defense = create_defense(db, student)
    response = client.patch(f"{TD}/{defense.id}", json={"status": "accepted"}, headers=auth(manager))
    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    history = _history(db, defense.id)
    assert [(h.previous_status, h.new_status, h.action) for h in history] == [("pending", "accepted", "status_updated")]
    assert history[0].actor_id == manager.id


def test_refuse_then_resubmit(client, db, manager, student):
    defense = create_defense(db, student)
    assert client.patch(f"{TD}/{defense.id}", json={"status": "declined"}, headers=auth(manager)).json()["status"] == "refused"
    assert _history(db, defense.id)[-1].action == "refused"
    assert client.patch(f"{TD}/{defense.id}", json={"status": "pending"}, headers=auth(manager)).status_code == 200


@pytest.mark.parametrize("target", ["scheduled", "evaluated"])
def test_pending_cannot_skip_acceptance(client, db, manager, student, target):
    defense = create_defense(db, student)
    response = client.patch(f"{TD}/{defense.id}", json={"status": target}, headers=auth(manager))
    assert response.status_code == 400
    assert "Invalid transition" in response.json()["detail"]


def test_unknown_status_is_rejected(client, db, manager, student):
    defense = create_defense(db, student)
    response = client.patch(f"{TD}/{defense.id}", json={"status": "archived"}, headers=auth(manager))
    assert response.status_code == 400


def test_scheduling_requires_date_time_and_room(client, db, manager, student):
    defense = create_defense(db, student, status="accepted")
    response = client.patch(f"{TD}/{defense.id}", json={"status": "scheduled"}, headers=auth(manager))
    assert response.status_code == 400


def test_schedule_with_jury_records_history(client, db, manager, student, professor):
    room = create_room(db)
    defense = create_defense(db, student, status="accepted")
    add_jury(db, defense, professor)
    response = client.patch(f"{TD}/{defense.id}", json=_schedule_payload(room), headers=auth(manager))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "scheduled" and body["room"]["id"] == room.id
    assert _history(db, defense.id)[-1].action == "scheduled"


def test_inactive_room_cannot_be_used(client, db, manager, student, professor):
    room = create_room(db, is_active=False)
    defense = create_defense(db, student, status="accepted")
    add_jury(db, defense, professor)
    assert client.patch(f"{TD}/{defense.id}", json=_schedule_payload(room), headers=auth(manager)).status_code == 404


def test_room_double_booking_is_409(client, db, manager, student, other_student, professor, other_professor):
    room = create_room(db)
    first = create_defense(db, student, status="accepted")
    second = create_defense(db, other_student, status="accepted")
    add_jury(db, first, professor)
    add_jury(db, second, other_professor)
    assert client.patch(f"{TD}/{first.id}", json=_schedule_payload(room), headers=auth(manager)).status_code == 200
    response = client.patch(f"{TD}/{second.id}", json=_schedule_payload(room), headers=auth(manager))
    assert response.status_code == 409


def test_jury_member_double_booking_is_409(client, db, manager, student, other_student, professor):
    room_a, room_b = create_room(db), create_room(db)
    first = create_defense(db, student, status="accepted")
    second = create_defense(db, other_student, status="accepted")
    add_jury(db, first, professor)
    add_jury(db, second, professor)
    assert client.patch(f"{TD}/{first.id}", json=_schedule_payload(room_a), headers=auth(manager)).status_code == 200
    assert client.patch(f"{TD}/{second.id}", json=_schedule_payload(room_b), headers=auth(manager)).status_code == 409


def test_professor_unavailability_is_409(client, db, manager, student, professor):
    room = create_room(db)
    defense = create_defense(db, student, status="accepted")
    add_jury(db, defense, professor)
    day = next_weekday(weekday=1)  # tuesday
    db.add(models.ProfessorAvailability(professor_id=professor.id, day_of_week=models.WeekDay.tuesday,
                                        start_time=time(14, 0), end_time=time(18, 0)))
    db.commit()
    payload = {"status": "scheduled", "defense_date": day.isoformat(), "defense_time": "09:00:00", "room_id": room.id}
    assert client.patch(f"{TD}/{defense.id}", json=payload, headers=auth(manager)).status_code == 409


# ------------------------------------------------------------------- jury
def test_jury_assignment_rules(client, db, manager, student, professor):
    defense = create_defense(db, student, status="accepted")
    url = f"{TD}/{defense.id}/jury"
    body = {"thesis_defense_id": defense.id, "professor_id": professor.id, "role": "president"}
    created = client.post(url, json=body, headers=auth(manager))
    assert created.status_code == 200
    assert created.json()["professor"]["user"]["id"] == professor.id
    assert client.post(url, json=body, headers=auth(manager)).status_code == 409
    assert client.post(url, json={**body, "thesis_defense_id": defense.id + 1}, headers=auth(manager)).status_code == 400
    assert client.post(url, json={**body, "professor_id": 999999}, headers=auth(manager)).status_code == 404
    assert len(client.get(url, headers=auth(manager)).json()) == 1


def test_jury_suggestions_use_keyword_fallback(client, db, manager, student, professor, other_professor):
    defense = create_defense(db, student)
    response = client.get(f"{TD}/{defense.id}/jury-suggestions?num_suggestions=2", headers=auth(manager))
    assert response.status_code == 200
    suggestions = response.json()
    assert len(suggestions) == 2
    assert {s["professor_id"] for s in suggestions} == {professor.id, other_professor.id}
    assert all(s["reason"].startswith("Specialty match") for s in suggestions)


# ---------------------------------------------------- cancel / reschedule
def test_cancel_scheduled_defense_returns_to_pending(client, db, manager, student, professor):
    room = create_room(db)
    defense = create_defense(db, student, status="accepted")
    add_jury(db, defense, professor)
    client.patch(f"{TD}/{defense.id}", json=_schedule_payload(room), headers=auth(manager))
    response = client.post(f"{TD}/{defense.id}/cancel", json={"reason": "Jury indisponible"}, headers=auth(manager))
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "pending" and body["room_id"] is None and body["cancellation_reason"] == "Jury indisponible"
    assert _history(db, defense.id)[-1].action == "cancelled"
    history = client.get(f"{TD}/{defense.id}/history", headers=auth(manager)).json()
    assert {h["action"] for h in history} == {"scheduled", "cancelled"}


def test_cancel_pending_defense_is_400(client, db, manager, student):
    defense = create_defense(db, student)
    assert client.post(f"{TD}/{defense.id}/cancel", json={"reason": "x"}, headers=auth(manager)).status_code == 400


def test_reschedule_scheduled_defense(client, db, manager, student, professor):
    room = create_room(db)
    defense = create_defense(db, student, status="accepted")
    add_jury(db, defense, professor)
    client.patch(f"{TD}/{defense.id}", json=_schedule_payload(room), headers=auth(manager))
    payload = {"defense_date": next_weekday(weekday=3).isoformat(), "defense_time": "14:00:00", "room_id": room.id}
    response = client.post(f"{TD}/{defense.id}/reschedule", json=payload, headers=auth(manager))
    assert response.status_code == 200
    assert response.json()["defense_time"] == "14:00:00"
    assert _history(db, defense.id)[-1].action == "rescheduled"


def test_reschedule_refused_defense_is_400(client, db, manager, student):
    room = create_room(db)
    defense = create_defense(db, student, status="refused")
    payload = {"defense_date": next_weekday().isoformat(), "defense_time": "10:00:00", "room_id": room.id}
    assert client.post(f"{TD}/{defense.id}/reschedule", json=payload, headers=auth(manager)).status_code == 400


# ------------------------------------------- BUG-08: state machine bypass
@pytest.mark.parametrize("status", ["pending", "evaluated"])
@pytest.mark.xfail(strict=True, reason="BUG-08: /reschedule ignores TRANSITIONS (pending/evaluated -> scheduled)")
def test_reschedule_respects_state_machine(client, db, manager, student, status):
    room = create_room(db)
    defense = create_defense(db, student, status=status)
    payload = {"defense_date": next_weekday().isoformat(), "defense_time": "10:00:00", "room_id": room.id}
    response = client.post(f"{TD}/{defense.id}/reschedule", json=payload, headers=auth(manager))
    assert response.status_code == 400


@pytest.mark.xfail(strict=True, reason="BUG-08: a defense can be scheduled with an empty jury")
def test_scheduling_requires_a_jury(client, db, manager, student):
    room = create_room(db)
    defense = create_defense(db, student, status="accepted")
    response = client.patch(f"{TD}/{defense.id}", json=_schedule_payload(room), headers=auth(manager))
    assert response.status_code == 400


# ------------------------------------------------- BUG-09: notifications
def _notifications(db, user):
    db.expire_all()
    return db.query(models.Notification).filter_by(user_id=user.id).all()


@pytest.mark.xfail(strict=True, reason="BUG-09: accepting a request does not notify the student")
def test_student_is_notified_when_request_is_accepted(client, db, manager, student):
    defense = create_defense(db, student)
    client.patch(f"{TD}/{defense.id}", json={"status": "accepted"}, headers=auth(manager))
    assert len(_notifications(db, student)) >= 1


@pytest.mark.xfail(strict=True, reason="BUG-09: jury assignment does not notify the professor")
def test_professor_is_notified_of_jury_assignment(client, db, manager, student, professor):
    defense = create_defense(db, student, status="accepted")
    body = {"thesis_defense_id": defense.id, "professor_id": professor.id, "role": "member"}
    assert client.post(f"{TD}/{defense.id}/jury", json=body, headers=auth(manager)).status_code == 200
    assert len(_notifications(db, professor)) >= 1


@pytest.mark.xfail(strict=True, reason="BUG-09: scheduling does not notify student nor jury")
def test_scheduling_notifies_student_and_jury(client, db, manager, student, professor):
    room = create_room(db)
    defense = create_defense(db, student, status="accepted")
    add_jury(db, defense, professor)
    assert client.patch(f"{TD}/{defense.id}", json=_schedule_payload(room), headers=auth(manager)).status_code == 200
    assert _notifications(db, student) and _notifications(db, professor)
