import pytest
from flask import request, url_for
from maskhub import models
from maskhub.entities.measurement.frontend import add_measurements_to_dataset_via_search
from maskhub.entities.measurement.search_add_to_dataset import add_to_dataset_search_lookup
from urllib.parse import parse_qs, urlparse
from werkzeug.datastructures import MultiDict


@pytest.mark.parametrize(
    "search_string, num_query_items",
    [
        pytest.param("id=1", 1, id="one_measurement_single_search_criteria"),
        pytest.param("id=1 die.id=1", 1, id="one_measurement_multi_search_criteria"),
        pytest.param("id>=1", 2, id="multiple_measurements_single_search_criteria"),
    ],
)
def test_successful_add_measurements_to_dataset_by_search_query(
    mocker,
    search_string,
    num_query_items,
    dataset,
    measurement_1,
    measurement_2,
):
    assert not dataset.measurements
    test_referrer_url = urlparse(url_for("frontend.measurement_search", search=search_string))
    mocker.patch(
        "maskhub.entities.measurement.search_add_to_dataset.parse_qs",
        return_value=parse_qs(test_referrer_url.query),
    )  # noqa
    measurement_ids = add_to_dataset_search_lookup()
    form_data = MultiDict(
        [
            ("dataset", dataset.id),
            ("measurement_ids", ",".join(map(str, measurement_ids))),
        ]
    )
    request.method = "POST"
    request.form = form_data
    add_measurements_to_dataset_via_search()
    models.db.session.refresh(dataset)
    assert len(dataset.measurements) == num_query_items


@pytest.mark.parametrize(
    "search_string",
    [
        pytest.param("", id="no_search_criteria_provided"),
        pytest.param("id>1", id="no_measurements_found_for_search_criteria"),
        pytest.param("id=1", id="violated_max_measurements_to_add_to_dataset"),
    ],
)
def test_unsuccessful_add_measurements_to_dataset_by_search_query(mocker, search_string, measurement):  # noqa
    test_referrer_url = urlparse(url_for("frontend.measurement_search", search=search_string))
    mocker.patch(
        "maskhub.entities.measurement.search_add_to_dataset.parse_qs",
        return_value=parse_qs(test_referrer_url.query),
    )  # noqa
    mocker.patch("maskhub.entities.measurement.search_add_to_dataset.MAX_MEASUREMENTS_TO_ADD_TO_DATASET_AT_A_TIME", new=0)
    response = add_to_dataset_search_lookup()
    assert not isinstance(response, set)
    assert response.status_code == 302
