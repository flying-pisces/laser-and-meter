import json
import pytest
from flask import url_for
from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe


@pytest.fixture()
def form_data(mask, run, teststation, spectrum_parquet):
    return {
        "mask_id": mask.id,
        "run_name": run.name,
        "lot_name": "lot",
        "wafer_name": "testwafer",
        "die_x": 0,
        "die_y": 0,
        "device_name": "ProcessMonitor_97",
        "type": "spectrum",
        "test_station_name": teststation.name,
        "meta": '{"Key": 1}',
        "test_meta": '{"Key": 1}',
        "raw_data": (spectrum_parquet, "spectrum.parquet"),
    }


@pytest.mark.parametrize(
    "update_key, update_value, status_code, subset_message",
    [
        pytest.param("mask_id", 9999, 400, "Could not find mask", id="invalid_mask_id"),
        pytest.param("run_name", "invalid", 400, "Could not find run", id="invalid_run_name"),
        pytest.param(
            "device_name",
            "invalid",
            400,
            "Could not find device",
            id="invalid_device_name",
        ),
        pytest.param(
            "test_station_name",
            "invalid",
            400,
            "Could not find station",
            id="invalid_test_station_name",
        ),
        pytest.param(
            "meta",
            "invalid",
            400,
            "Could not parse measurement metadata",
            id="invalid_meta",
        ),
        pytest.param(
            "test_meta",
            "invalid",
            400,
            "Could not parse test/tool metadata",
            id="invalid_test_meta",
        ),
        pytest.param(
            "raw_data",
            (b"", "spectrum.txt"),
            400,
            "Could not upload raw data file",
            id="invalid_raw_data_file",
        ),
    ],
    ids=lambda data: data[0],
)
def test_endpoint_validation_errors(
    aclient,
    form_data,
    update_key,
    update_value,
    status_code,
    subset_message,
):
    request_args = form_data.copy()
    request_args[update_key] = update_value
    response = aclient.post(url_for("api.measurements"), data=request_args)
    assert response.status_code == status_code
    assert subset_message in response.json["message"]


@pytest.mark.parametrize(
    "meas_format",
    [
        pytest.param("json", id="post_json_file"),
        pytest.param("parquet", id="post_parquet_file"),
    ],
    ids=lambda data: data[0],
)
def test_successful_measurement_posts(aclient, die, form_data, meas_format, spectrum, heuristic):
    assert models.Measurement.query.count() == 0
    assert models.HeuristicResult.query.count() == 0
    assert models.Analysis.query.count() == 0

    endpoint_form_data = form_data.copy()
    if meas_format == "json":
        endpoint_form_data["raw_data"] = (spectrum, spectrum.filename)
    response = aclient.post(url_for("api.measurements"), data=endpoint_form_data)
    assert response.status_code == 200
    assert response.json["id"] == 1

    measurement = models.Measurement.query.get(response.json["id"])

    assert models.Measurement.query.count() == 1
    assert models.HeuristicResult.query.count() == 1
    assert models.Analysis.query.count() == 3

    get_measurement_file_response = aclient.get(url_for("frontend.measurement_raw", measurement_id=measurement.id))
    assert get_measurement_file_response.status_code == 200
    assert measurement.test_meta == json.loads(endpoint_form_data["test_meta"])
    _validate_meta_keys(measurement.meta)
    assert measurement.idempotency_hash
    data_df = measurement_to_dataframe(measurement)
    assert not data_df.empty


def _validate_meta_keys(meta: dict):
    enriched_meta_keys = [
        "die",
        "lot",
        "wafer",
        "device",
        "mask_id",
        "station",
        "device_group",
    ]
    test_added_key = ["Key"]
    for key in enriched_meta_keys + test_added_key:
        assert meta.get(key)
