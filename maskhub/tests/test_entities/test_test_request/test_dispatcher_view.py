import pytest
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.planning_board import (
    PLANNING_VIEW_COLUMN_LIST_AND_ORDER,
    _get_test_requests_aggregated_view_data_maskhub,
    _merge_maskhub_mes_data,
    _reorder_table_data,
)

test_request_statuses = [
    TestRequestStatus.test_definition_inbox.name,
    TestRequestStatus.pre_queue.name,
    TestRequestStatus.test_queue.name,
    TestRequestStatus.engineering_testing.name,
    TestRequestStatus.testing_in_progress.name,
]


def test_get_test_request_maskhub_data_one_test_request(
    aclient, mask, first_testrequest
):
    test_request_data = _get_test_requests_aggregated_view_data_maskhub(
        filters=False, test_request_statuses=test_request_statuses
    )
    assert test_request_data[0][0] == first_testrequest.id
    assert test_request_data[0][1] == mask.name
    assert test_request_data[0][2] == mask.id


def test_get_test_request_maskhub_data_three_test_request(
    aclient, mask, testrequest, first_testrequest, second_testrequest
):
    test_request_data = _get_test_requests_aggregated_view_data_maskhub(
        filters=False, test_request_statuses=test_request_statuses
    )
    assert test_request_data[0][0] == first_testrequest.id
    assert test_request_data[0][1] == mask.name
    assert test_request_data[0][2] == mask.id

    assert test_request_data[1][0] == second_testrequest.id
    assert test_request_data[1][1] == mask.name
    assert test_request_data[1][2] == mask.id
    assert len(test_request_data) == 2


def test_get_test_request_maskhub_data_three_test_request_two_completed(
    aclient, mask, testrequest, first_testrequest, third_testrequest
):
    test_request_data = _get_test_requests_aggregated_view_data_maskhub(
        filters=False, test_request_statuses=test_request_statuses
    )
    assert test_request_data[0][0] == first_testrequest.id
    assert test_request_data[0][1] == mask.name
    assert test_request_data[0][2] == mask.id

    with pytest.raises(IndexError):
        test_request_data[1]

    assert len(test_request_data) == 1


def test_merge_maskhub_mes_data_and_reorder(first_testrequest, second_testrequest):
    mock_mes_data = [
        {
            "hours_here": 1,
            "test_request_id": str(first_testrequest.id),
            "mes_current_step": "Dummy Step",
        },
        {
            "hours_here": None,
            "test_request_id": str(second_testrequest.id),
            "mes_current_step": "Dummy Step",
        },
    ]

    merged_data = _merge_maskhub_mes_data(
        mock_mes_data,
        _get_test_requests_aggregated_view_data_maskhub(
            filters=False,
            test_request_statuses=test_request_statuses,
        ),
        completed_test_request_ids=[],
    )

    assert merged_data[0]["hours_here"] == 1
    assert merged_data[0]["test_request_id"] == str(first_testrequest.id)

    assert merged_data[1]["hours_here"] is None
    assert merged_data[1]["test_request_id"] == str(second_testrequest.id)

    reordered_dict = _reorder_table_data(merged_data, PLANNING_VIEW_COLUMN_LIST_AND_ORDER)
    for dic in reordered_dict:
        dict_keys = list(dic.keys())

        assert dict_keys == PLANNING_VIEW_COLUMN_LIST_AND_ORDER
