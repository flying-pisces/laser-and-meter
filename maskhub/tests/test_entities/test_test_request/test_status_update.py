from datetime import datetime, timedelta, timezone

import pytest
from flask import session

from maskhub.models import TestRequest
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.status_update import step_forward


@pytest.fixture
def on_status_change(mocker):
    return mocker.patch("maskhub.entities.test_request.notify.on_status_change")


@pytest.mark.parametrize(
    "original_status,minimum_status",
    [
        (TestRequestStatus.test_definition_inbox, TestRequestStatus.incoming_wip),
        (TestRequestStatus.incoming_wip, TestRequestStatus.operations_inbox),
        (TestRequestStatus.test_definition_inbox, TestRequestStatus.operations_inbox),
        (TestRequestStatus.incoming_wip, TestRequestStatus.testing_in_progress),
        (TestRequestStatus.operations_inbox, TestRequestStatus.testing_in_progress),
        (TestRequestStatus.test_queue, TestRequestStatus.testing_in_progress),
    ],
)
def test_steps_forward_from_any_previous_status(
    database, user, on_status_change, original_status, minimum_status
):
    session["user"] = {"preferred_username": user.username}
    now = datetime.now(timezone.utc)
    created_date = now - timedelta(days=30)
    test_request = TestRequest(
        updated=created_date,
        status=original_status.name,
    )
    step_forward(test_request, minimum_status)

    assert test_request.status == minimum_status.name
    assert test_request.updated >= now
    assert not database.session.dirty
    on_status_change.assert_called_once_with(test_request, user)


def test_no_notification_if_commit_fails(mocker, database, user, on_status_change):
    session["user"] = {"preferred_username": user.username}
    mocker.patch.object(database.session, "commit").side_effect = RuntimeError(
        "Could not commit"
    )
    now = datetime.now(timezone.utc)
    new_status = TestRequestStatus.testing_in_progress
    created_date = now - timedelta(days=30)
    test_request = TestRequest(
        updated=created_date,
        status=TestRequestStatus.incoming_wip.name,
    )

    with pytest.raises(RuntimeError):
        step_forward(test_request, new_status)

    assert test_request.status == new_status.name
    on_status_change.assert_not_called()


@pytest.mark.parametrize(
    "original_status,minimum_status",
    [
        (TestRequestStatus.completed, TestRequestStatus.testing_in_progress),
        (TestRequestStatus.completed, TestRequestStatus.test_queue),
        (TestRequestStatus.completed, TestRequestStatus.operations_inbox),
        (TestRequestStatus.completed, TestRequestStatus.test_definition_inbox),
        (TestRequestStatus.completed, TestRequestStatus.incoming_wip),
        (TestRequestStatus.archived, TestRequestStatus.test_definition_inbox),
        (TestRequestStatus.testing_in_progress, TestRequestStatus.operations_inbox),
        (TestRequestStatus.test_queue, TestRequestStatus.operations_inbox),
    ],
)
def test_does_not_step_backward(
    database, user, on_status_change, original_status, minimum_status
):
    session["user"] = {"preferred_username": user.username}

    now = datetime.now(timezone.utc)
    created_date = now - timedelta(days=30)
    test_request = TestRequest(updated=created_date, status=original_status.name)

    step_forward(test_request, minimum_status)

    assert test_request.status == original_status.name
    assert test_request.updated == created_date
    on_status_change.assert_not_called()


def test_does_not_edit_the_existing_status(database, user, on_status_change):
    session["user"] = {"preferred_username": user.username}

    original_status = TestRequestStatus.completed

    now = datetime.now(timezone.utc)
    created_date = now - timedelta(days=30)
    test_request = TestRequest(updated=created_date, status=original_status.name)

    step_forward(test_request, original_status)

    assert test_request.status == original_status.name
    assert test_request.updated == created_date
    on_status_change.assert_not_called()
