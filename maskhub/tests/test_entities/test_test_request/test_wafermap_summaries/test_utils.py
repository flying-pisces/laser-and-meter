import pandas as pd
import pytest
from maskhub import models
from maskhub.entities.testsite.utils import wafermap_to_coordinates
from maskhub.entities.test_request.wafermap_summaries.utils import (
    augment_table_with_testsite_coords,
    get_wafermap_and_error_message_if_exists,
)
from sqlalchemy import func


@pytest.fixture
def no_mask_test_request(database, user):
    request = models.TestRequest(
        updated=func.now(),
        mask_id=None,
        meta={
            "form_data": {},
        },
        requestor=user,
    )
    database.session.add(request)
    database.session.commit()
    return request


@pytest.fixture
def no_testsite_test_request(database, user, mask_empty_no_testsite):
    request = models.TestRequest(
        updated=func.now(),
        mask_id=mask_empty_no_testsite.id,
        meta={
            "form_data": {},
        },
        requestor=user,
    )
    database.session.add(request)
    database.session.commit()
    return request


@pytest.fixture
def testsite_with_no_coords_test_request(database, user, mask_empty_no_testsite, testsite_with_empty_coords):
    mask_empty_no_testsite.testsite_id = testsite_with_empty_coords.id
    request = models.TestRequest(
        updated=func.now(),
        mask_id=mask_empty_no_testsite.id,
        meta={
            "form_data": {},
        },
        requestor=user,
    )
    database.session.add(request)
    database.session.commit()
    return request


@pytest.mark.parametrize(
    "test_request_fixture_or_id, error_message",
    [
        pytest.param(
            9999, "No test request found with the given ID.", id="test_request_not_in_database",
        ),
        pytest.param(
            "no_mask_test_request", "No mask associated with the test request.", id="test_request_with_nullable_mask"
        ),
        pytest.param(
            "no_testsite_test_request",
            "No testsite associated with test request mask.",
            id="test_request_with_no_testsite"
        ),
        pytest.param(
            "testsite_with_no_coords_test_request",
            "No coordinates found for testsite associated with test request mask.",
            id="test_request_with_no_testsite_coordinates"
        ),
    ]
)
def test_wafermap_error_handling_message(
    aclient,
    request,
    test_request_fixture_or_id,
    error_message,
    no_mask_test_request,
    no_testsite_test_request,
):
    if not isinstance(test_request_fixture_or_id, int):
        test_request = request.getfixturevalue(test_request_fixture_or_id)
        test_request_id = models.TestRequest.query.get(test_request.id).id
    else:
        test_request_id = test_request_fixture_or_id

    coords, message = get_wafermap_and_error_message_if_exists(test_request_id)
    assert isinstance(coords, list) and not coords
    assert isinstance(message, str)
    assert error_message in message


def test_wafermap_gets_correct_coords(aclient, wafer_test_request):
    coords, message = get_wafermap_and_error_message_if_exists(wafer_test_request.id)
    assert coords == wafermap_to_coordinates(wafer_test_request.mask.testsite)
    assert not message and isinstance(message, str)


@pytest.mark.parametrize(
    "coords, table_to_augment, augmented_table",
    [
        pytest.param(
            [(0, 0), (0, 1)],
            pd.DataFrame(
                [
                    ["wafer1", 0, 0, True, 4],
                    ["wafer1", 0, 1, True, 5],
                ],
                columns=["wafer", "x", "y", "measured", "plot_count"]
            ),
            pd.DataFrame(
                [
                    [0, 0, "wafer1", True, 4],
                    [0, 1, "wafer1", True, 5],
                ],
                columns=["x", "y", "wafer", "measured", "plot_count"]
            ),
            id="single_wafer_no_coords_dropped_in_augmented_df"
        ),
        pytest.param(
            [(0, 0), (0, 1), (1, 1)],
            pd.DataFrame(
                [
                    ["wafer1", 0, 0, True, 4],
                    ["wafer1", 0, 1, True, 5],
                ],
                columns=["wafer", "x", "y", "measured", "plot_count"]
            ),
            pd.DataFrame(
                [
                    [0, 0, "wafer1", True, 4],
                    [0, 1, "wafer1", True, 5],
                    [1, 1, "wafer1", 'False', '0'],
                ],
                columns=["x", "y", "wafer", "measured", "plot_count"]
            ),
            id="single_wafer_coords_not_measured_filled_with_missing_values",
        ),
        pytest.param(
            [(0, 0), (0, 1)],
            pd.DataFrame(
                [
                    ["wafer1", 0, 0, True, 4],
                    ["wafer1", 0, 1, True, 5],
                    ["wafer1", 1, 1, True, 14]
                ],
                columns=["wafer", "x", "y", "measured", "plot_count"]
            ),
            pd.DataFrame(
                [
                    [0, 0, "wafer1", True, 4],
                    [0, 1, "wafer1", True, 5],
                ],
                columns=["x", "y", "wafer", "measured", "plot_count"]
            ),
            id="single_wafer_non_testsite_coords_not_in_augmented_df",
        ),
        pytest.param(
            [(0, 0), (0, 1)],
            pd.DataFrame(
                [
                    ["wafer1", 0, 0, True, 4],
                    ["wafer1", 0, 1, True, 76],
                    ["wafer2", 0, 0, True, 5],
                    ["wafer2", 0, 1, True, 31]
                ],
                columns=["wafer", "x", "y", "measured", "plot_count"]
            ),
            pd.DataFrame(
                [
                    [0, 0, "wafer1", True, 4],
                    [0, 0, "wafer2", True, 5],
                    [0, 1, "wafer1", True, 76],
                    [0, 1, "wafer2", True, 31],
                ],
                columns=["x", "y", "wafer", "measured", "plot_count"]
            ),
            id="multiple_wafer_no_coords_dropped_in_augmented_df",
        ),
        pytest.param(
            [(0, 0), (0, 1), (2, 1), (5, 4)],
            pd.DataFrame(
                [
                    ["wafer1", 0, 0, True, 4],
                    ["wafer1", 0, 1, True, 76],
                    ["wafer2", 0, 0, True, 5],
                    ["wafer2", 0, 1, True, 31]
                ],
                columns=["wafer", "x", "y", "measured", "plot_count"]
            ),
            pd.DataFrame(
                [
                    [0, 0, "wafer1", True, 4],
                    [0, 0, "wafer2", True, 5],
                    [0, 1, "wafer1", True, 76],
                    [0, 1, "wafer2", True, 31],
                    [2, 1, "wafer1", 'False', '0'],
                    [2, 1, "wafer2", 'False', '0'],
                    [5, 4, "wafer1", 'False', '0'],
                    [5, 4, "wafer2", 'False', '0'],
                ],
                columns=["x", "y", "wafer", "measured", "plot_count"]
            ),
            id="multiple_wafers_coords_not_measured_filled_with_missing_values",
        ),
        pytest.param(
            [(0, 0), (0, 1)],
            pd.DataFrame(
                [
                    ["wafer1", 0, 0, True, 4],
                    ["wafer1", 0, 1, True, 76],
                    ["wafer1", 0, 4, True, 124],
                    ["wafer2", 0, 0, True, 5],
                    ["wafer2", 0, 1, True, 31],
                    ["wafer2", 0, 7, True, 341],
                ],
                columns=["wafer", "x", "y", "measured", "plot_count"]
            ),
            pd.DataFrame(
                [
                    [0, 0, "wafer1", True, 4],
                    [0, 0, "wafer2", True, 5],
                    [0, 1, "wafer1", True, 76],
                    [0, 1, "wafer2", True, 31],
                ],
                columns=["x", "y", "wafer", "measured", "plot_count"]
            ),
            id="multiple_wafers_non_testsite_coords_not_in_augmented_df",
        ),
    ]
)
def test_augment_table_with_testsite_coords(coords, table_to_augment, augmented_table):
    result_df = augment_table_with_testsite_coords(coords, table_to_augment)
    pd.testing.assert_frame_equal(result_df, augmented_table)
