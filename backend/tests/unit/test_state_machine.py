"""Characterisation tests for Member 2's defense state machine (not modified).

These document the *declared* transition table. The API-level bypasses of this
table (BUG-08) are covered in tests/api/test_manager_workflow.py.
"""

import itertools

import pytest

from app.api import thesis_defense as td

STATUSES = ["pending", "accepted", "refused", "scheduled", "evaluated"]

EXPECTED_ALLOWED = {
    ("pending", "accepted"),
    ("pending", "refused"),
    ("accepted", "scheduled"),
    ("accepted", "refused"),
    ("refused", "pending"),
    ("scheduled", "pending"),
    ("scheduled", "evaluated"),
    ("scheduled", "refused"),
}


def test_status_vocabulary():
    assert td.VALID_STATUSES == set(STATUSES)
    assert set(td.TRANSITIONS) == set(STATUSES)


@pytest.mark.parametrize("current, target", list(itertools.product(STATUSES, STATUSES)))
def test_transition_matrix(current, target):
    expected = current == target or (current, target) in EXPECTED_ALLOWED
    assert td._can_transition(current, target) is expected


def test_evaluated_is_terminal():
    assert td.TRANSITIONS["evaluated"] == set()
    for target in STATUSES:
        if target != "evaluated":
            assert not td._can_transition("evaluated", target)


@pytest.mark.parametrize("raw, normalized", [("Declined", "refused"), ("  ACCEPTED ", "accepted"), (None, None)])
def test_normalize_status(raw, normalized):
    assert td._normalize_status(raw) == normalized


def test_missing_status_is_treated_as_pending():
    assert td._can_transition(None, "accepted")
    assert not td._can_transition(None, "scheduled")


def test_cannot_skip_acceptance():
    assert not td._can_transition("pending", "scheduled")
    assert not td._can_transition("pending", "evaluated")
    assert not td._can_transition("accepted", "evaluated")
