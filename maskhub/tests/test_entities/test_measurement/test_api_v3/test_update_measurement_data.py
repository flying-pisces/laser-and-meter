import pytest
from flask import url_for
from maskhub import models
from maskhub.storage import get_measurement_file_data


@pytest.fixture()
def form_data():
    return {
        "meta": "",
        "test_meta": "",
        "raw_data": "",
    }


@pytest.mark.parametrize(
    "update_key, update_value, error_subset_message",
    [
        pytest.param(
            "",
            "",
            "One of 'meta', 'test_meta', or 'raw_data' must be specified to update measurement.",
            id="empty_args"
        ),
        pytest.param("meta", "invalid", "Could not parse measurement meta", id="invalid_meta"),
        pytest.param("test_meta", "invalid", "Could not parse measurement test_meta", id="invalid_test_meta"),
        pytest.param(
            "raw_data",
            (b"", "spectrum.txt"),
            "Could not upload raw data file",
            id="invalid_raw_data_file",
        ),
    ]
)
def test_invalid_update_measurement_data_calls(
    aclient,
    measurement,
    form_data,
    update_key,
    update_value,
    error_subset_message,
):
    previous_idempotency_hash = measurement.idempotency_hash
    previous_meta = measurement.meta
    previous_test_meta = measurement.test_meta
    previous_raw_data = get_measurement_file_data(measurement.filename).read()
    previous_measurement_size = measurement.size
    previous_heuristic_results = measurement.heuristic_results
    previous_analysis = measurement.analysis

    request_args = form_data.copy()
    request_args[update_key] = update_value
    response = aclient.put(url_for("api.measurement_data", id=measurement.id), data=request_args)
    models.db.session.refresh(measurement)
    assert response.status_code == 400
    assert error_subset_message in response.json["message"]
    assert previous_idempotency_hash == measurement.idempotency_hash
    assert previous_meta == measurement.meta
    assert previous_test_meta == measurement.test_meta
    assert previous_raw_data == get_measurement_file_data(measurement.filename).read()
    assert previous_measurement_size == measurement.size
    assert previous_heuristic_results == measurement.heuristic_results
    assert previous_analysis == measurement.analysis


@pytest.mark.parametrize(
    "update_key, update_value",
    [
        pytest.param("meta", '{"a": 2}', id="change_only_meta"),
        pytest.param("test_meta", '{"test_station_metadata": {"measurement_status": 2} }', id="change_only_test_meta"),
    ]
)
def test_update_measurement_metadata_fields(
    aclient,
    heuristic,
    measurement_analysis,
    form_data,
    update_key,
    update_value,
):
    measurement = models.Measurement.query.first()
    previous_idempotency_hash = measurement.idempotency_hash
    previous_update_key = getattr(measurement, update_key)

    request_args = form_data.copy()
    request_args[update_key] = update_value
    response = aclient.put(url_for("api.measurement_data", id=measurement.id), data=request_args)
    models.db.session.refresh(measurement)
    assert response.status_code == 200
    assert previous_idempotency_hash != measurement.idempotency_hash
    assert getattr(measurement, update_key) != previous_update_key
    # There used to be one analysis that got deleted and one heuristic that got retriggered
    assert measurement.analysis == []
    assert len(measurement.heuristic_results) == 1


def test_update_measurement_raw_data(aclient, heuristic, measurement_analysis, spectrum_parquet):
    measurement = models.Measurement.query.first()
    previous_idempotency_hash = measurement.idempotency_hash
    previous_filename = measurement.filename
    previous_size = measurement.size
    previous_raw_data = get_measurement_file_data(measurement.filename).read()
    response = aclient.put(
        url_for("api.measurement_data", id=measurement.id),
        data={"raw_data": (spectrum_parquet, "spectrum.parquet")}
    )
    models.db.session.refresh(measurement)
    assert response.status_code == 200

    assert previous_size != measurement.size
    assert previous_filename != measurement.filename
    assert previous_idempotency_hash != measurement.idempotency_hash
    assert get_measurement_file_data(measurement.filename).read() != previous_raw_data
    # There used to be one analysis that got deleted and one heuristic that got retriggered
    assert measurement.analysis == []
    assert len(measurement.heuristic_results) == 1

    with pytest.raises(FileNotFoundError):
        get_measurement_file_data(previous_filename)
