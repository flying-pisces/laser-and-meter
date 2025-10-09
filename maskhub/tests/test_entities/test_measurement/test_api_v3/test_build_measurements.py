import json
import pytest
from flask import url_for
from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe


@pytest.fixture()
def form_data(run, teststation, subassembly, optical_path, optical_path_subassembly_definition_link, spectrum_parquet):
    return {
        "run_name": run.name,
        "type": "spectrum",
        "test_station_name": teststation.name,
        "subassembly_name": subassembly.name,
        "optical_path_name": optical_path.name,
        "meta": '{"Key": 1}',
        "test_meta": '{"Key": 1}',
        "raw_data": (spectrum_parquet, "spectrum.parquet"),
    }


@pytest.mark.parametrize(
    "update_key, update_value, status_code, subset_message",
    [
        pytest.param(
            "run_name", "invalid", 400, "Could not find run", id="invalid_run_name"
        ),
        pytest.param(
            "test_station_name",
            "invalid",
            400,
            "Could not find station",
            id="invalid_test_station_name",
        ),
        pytest.param(
            "subassembly_name",
            "invalid",
            400,
            "Could not find subassembly",
            id="invalid_subassembly_name",
        ),
        pytest.param(
            "optical_path_name",
            "invalid",
            400,
            "Could not find optical path",
            id="invalid_optical_path_on_subassembly",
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
    response = aclient.post(url_for("api.measurements_subassemblies"), data=request_args)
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
def test_successful_subassembly_no_optical_path_measurement_post(
    aclient, form_data, meas_format, spectrum, heuristic
):
    assert models.Measurement.query.count() == 0
    assert models.HeuristicResult.query.count() == 0

    endpoint_form_data = form_data.copy()
    endpoint_form_data.pop("optical_path_name")
    if meas_format == "json":
        endpoint_form_data["raw_data"] = (spectrum, spectrum.filename)

    response = aclient.post(url_for("api.measurements_subassemblies"), data=endpoint_form_data)
    assert response.status_code == 200
    assert response.json["id"] == 1

    measurement = models.Measurement.query.get(response.json["id"])

    assert models.Measurement.query.count() == 1
    assert models.HeuristicResult.query.count() == 1

    get_measurement_file_response = aclient.get(
        url_for("frontend.measurement_raw", measurement_id=measurement.id)
    )
    assert get_measurement_file_response.status_code == 200
    assert measurement.test_meta == json.loads(endpoint_form_data["test_meta"])
    _validate_meta_keys(endpoint_form_data.get("optical_path_name"), measurement.meta)
    assert measurement.idempotency_hash
    data_df = measurement_to_dataframe(measurement)
    assert not data_df.empty
    assert len(models.Subassembly.query.get(1).measurements) == 1


@pytest.mark.parametrize(
    "meas_format",
    [
        pytest.param("json", id="post_json_file"),
        pytest.param("parquet", id="post_parquet_file"),
    ],
    ids=lambda data: data[0],
)
def test_successful_subassembly_with_optical_path_measurement_post(
    aclient, form_data, meas_format, spectrum, heuristic
):
    assert models.Measurement.query.count() == 0
    assert models.HeuristicResult.query.count() == 0

    endpoint_form_data = form_data.copy()
    if meas_format == "json":
        endpoint_form_data["raw_data"] = (spectrum, spectrum.filename)

    response = aclient.post(url_for("api.measurements_subassemblies"), data=endpoint_form_data)
    assert response.status_code == 200
    assert response.json["id"] == 1

    measurement = models.Measurement.query.get(response.json["id"])

    assert models.Measurement.query.count() == 1
    assert models.HeuristicResult.query.count() == 1

    get_measurement_file_response = aclient.get(
        url_for("frontend.measurement_raw", measurement_id=measurement.id)
    )
    assert get_measurement_file_response.status_code == 200
    assert measurement.test_meta == json.loads(endpoint_form_data["test_meta"])
    _validate_meta_keys(endpoint_form_data.get("optical_path_name"), measurement.meta)
    assert measurement.idempotency_hash
    data_df = measurement_to_dataframe(measurement)
    assert not data_df.empty
    assert len(models.OpticalPath.query.get(1).measurements) == 1


def _validate_meta_keys(optical_path_name: str, meta: dict):
    enriched_meta_keys = [
        "subassembly",
        "station",
    ]
    if optical_path_name:
        enriched_meta_keys + ["optical_path"]
    test_added_key = ["Key"]
    for key in enriched_meta_keys + test_added_key:
        assert meta.get(key)
