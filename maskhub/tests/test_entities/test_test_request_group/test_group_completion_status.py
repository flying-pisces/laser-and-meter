import pytest
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request_group.frontend import (
    associate_test_requests_to_test_request_group,
)
from maskhub.entities.test_request_group.extra_search_data import (
    group_completion_status,
)
from maskhub import models


def test_group_completion_status(
    database, testrequest, second_testrequest, test_request_group
):
    associate_test_requests_to_test_request_group(
        test_request_group.id, [testrequest.id, second_testrequest.id]
    )
    assert (
        group_completion_status([test_request_group.id])[test_request_group.id] is False
    )

    second_testrequest.status = TestRequestStatus.completed.name
    models.db.session.add(second_testrequest)
    models.db.session.commit()

    assert (
        group_completion_status([test_request_group.id])[test_request_group.id] is True
    )


def test_group_completion_status_without_test_requests(database, test_request_group):
    with pytest.raises(KeyError):
        group_completion_status([test_request_group.id])[test_request_group.id]
