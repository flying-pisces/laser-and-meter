import pytest
from maskhub.wafermap import get_bounding_box


@pytest.mark.parametrize(
    "coordinates, bbox",
    [
        pytest.param({}, [[0, 0], [0, 0]], id="empty"),
        pytest.param(
            {(None, None): "dummy"},
            [[0, 0], [0, 0]],
            id="individual_all_none_coords",
        ),
        pytest.param(
            {(3, None): "dummy_values"},
            [[3, 0], [3, 0]],
            id="individual_y_none_coord",
        ),
        pytest.param(
            {(None, 4): "dummy_values"},
            [[0, 4], [0, 4]],
            id="individual_x_none_coord",
        ),
        pytest.param(
            {(7, None): "dummy_values", (None, 4): "dummy_values"},
            [[7, 4], [7, 4]],
            id="multiple_y_x_none_coords",
        ),
        pytest.param(
            {(None, 1): "dummy_values", (5, None): "dummy_values"},
            [[5, 1], [5, 1]],
            id="multiple_x_y_none_coords",
        ),
    ],
    ids=lambda data: data[0],
)
def test_bounding_box_generation_for_unspecified_die_coordinates(coordinates, bbox):
    assert get_bounding_box(coordinates) == bbox


@pytest.mark.parametrize(
    "coordinates, bbox",
    [
        pytest.param(
            {(1, 4): "dummy"},
            [[1, 4], [1, 4]],
            id="single_valid_coordinates",
        ),
        pytest.param(
            {(3, 4): "dummy_values", (2, 6): "dummy_values"},
            [[2, 4], [3, 6]],
            id="multiple_valid_coordinates",
        ),
        pytest.param(
            {(0, 4): "dummy_values", (1, 4): "dummy_values"},
            [[0, 4], [1, 4]],
            id="valid_0",
        ),
    ],
    ids=lambda data: data[0],
)
def test_bounding_box_generation_for_valid_die_coordinates(coordinates, bbox):
    assert get_bounding_box(coordinates) == bbox
