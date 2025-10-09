from maskhub.entities.test_request_group.frontend import (
    associate_test_requests_to_test_request_group,
    remove_test_requests_from_test_request_group,
)
from maskhub import models


def test_one_test_request_linking_unlinking(aclient, testrequest, test_request_group):
    associate_test_requests_to_test_request_group(
        test_request_group.id, [testrequest.id]
    )
    assert (
        models.TestRequest.query.filter(
            models.TestRequest.test_request_group_id == test_request_group.id
        ).count()
        == 1
    )

    remove_test_requests_from_test_request_group(test_request_group.id)
    assert (
        models.TestRequest.query.filter(
            models.TestRequest.test_request_group_id == test_request_group.id
        ).count()
        == 0
    )


def test_two_test_request_linking_unlinking(
    aclient, testrequest, second_testrequest, test_request_group
):
    associate_test_requests_to_test_request_group(
        test_request_group.id, [testrequest.id, second_testrequest.id]
    )
    assert (
        models.TestRequest.query.filter(
            models.TestRequest.test_request_group_id == test_request_group.id
        ).count()
        == 2
    )

    remove_test_requests_from_test_request_group(test_request_group.id)
    assert (
        models.TestRequest.query.filter(
            models.TestRequest.test_request_group_id == test_request_group.id
        ).count()
        == 0
    )
