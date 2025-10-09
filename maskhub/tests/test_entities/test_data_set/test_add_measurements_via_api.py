import pytest
from flask import url_for
from maskhub import models


@pytest.mark.parametrize(
    "dataset_id, measurement_ids",
    [
        pytest.param(999, [1], id="bad_dataset_id_provided"),
        pytest.param(2, [999], id="bad_measurement_ids_provided"),
    ],
)
def test_no_dataset_or_measurements_to_add_via_api(
    aclient,
    dataset_id,
    measurement_ids,
):
    response = aclient.post(
        url_for("apiv2.dataset_add_measurements", id=dataset_id),
        data=(dict(measurement_ids=measurement_ids))
    )
    assert response.status_code == 404


@pytest.mark.parametrize(
    "dataset_id, measurement_ids",
    [
        pytest.param(1, [1], id="single_measurement_add_to_dataset"),
        pytest.param(1, [1, 2], id="multi_measurement_add_to_dataset"),
    ],
)
def test_add_measurements_to_dataset_via_api(
    aclient,
    dataset_id,
    measurement_ids,
    dataset,
    measurement_1,
    measurement_2
):
    response = aclient.post(
        url_for("apiv2.dataset_add_measurements", id=dataset_id),
        data=(dict(measurement_ids=measurement_ids))
    )
    assert response.status_code == 200
    models.db.session.refresh(dataset)
    assert len(dataset.measurements) == len(measurement_ids)
