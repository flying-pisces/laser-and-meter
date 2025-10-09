from maskhub import models
from maskhub.entities.test_request.enums import TestRequestStatus

COMPLETED_TEST_REQUESTS_STATUSES = [
    TestRequestStatus.completed.name,
    TestRequestStatus.archived.name,
]


def group_completion_status(test_request_group_ids: list[int]):
    completion_flags = {}
    test_request_groups = (
        models.TestRequestGroup.query
        .join(models.TestRequest)
        .filter(models.TestRequest.test_request_group_id.in_(test_request_group_ids))
        .all()
    )
    for test_request_group in test_request_groups:
        completion_flags[test_request_group.id] = all(
            [
                t.status in COMPLETED_TEST_REQUESTS_STATUSES
                for t in test_request_group.test_requests
            ]
        )

    return completion_flags
