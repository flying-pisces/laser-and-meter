from io import BytesIO
from unittest.mock import ANY

import pytest

from flask import url_for

from maskhub import models
from maskhub.entities.metrology_request.metrology_data import (
    trigger_measurement_data_parsing,
    process_metrology_data_json,
)
from maskhub.models import CloudJobType
from tests import TEST_DATA_PATH


@pytest.fixture(scope="function")
def metrology_station(aclient):
    metrology_station = dict(
        name="AFM01",
    )
    response = aclient.post(url_for("apiv2.metrologystations"), data=metrology_station)
    return models.MetrologyStation.query.get(response.json["id"])


@pytest.fixture(scope="function")
def metrology_request(aclient):
    metrology_request = dict(
        request_name="my request",
        priority=1,
        wafer_name="ABCDEFGH1234",
    )
    response = aclient.post(url_for("apiv2.metrology_requests"), data=metrology_request)
    return models.MetrologyRequest.query.get(response.json["id"])


@pytest.fixture(scope="function")
def metrology_step(aclient, metrology_station, metrology_request):
    metrology_step = dict(
        recipe="",
        instruction="",
        station_name=metrology_station.name,
        metrology_request_id=metrology_request.id,
    )
    response = aclient.post(url_for("apiv2.metrologysteps"), data=metrology_step)
    return models.MetrologyStep.query.get(response.json["id"])


@pytest.fixture(scope="function")
def metrology_data(aclient, metrology_step, mock_metrology_s3):
    table_filepath = (
        TEST_DATA_PATH / "metrology_request" / "metrology_data_table_vse.json"
    )
    metrology_data = dict(
        filename=table_filepath,
        metrology_step_id=metrology_step.id,
    )
    response = aclient.post(url_for("apiv2.metrologydata"), data=metrology_data)
    return models.MetrologyData.query.get(response.json["id"])


@pytest.fixture
def job_meta(cloud_job, metrology_step, metrology_data):
    return {
        "input_filename": metrology_data.filename,
        "station": metrology_step.station_name,
        "metrology_data_id": metrology_data.id,
        "job_type": CloudJobType.storage.value,
        "target_model": models.MetrologyData.model_name,
        "job_id": cloud_job.id,
    }


@pytest.fixture
def mock_get_metrology_data_file_contents(mocker):
    return mocker.patch(
        "maskhub.entities.metrology_request.metrology_data.get_metrology_data_file_contents"
    )


def test_trigger_queue_with_function(
    mocker, database, metrology_data, metrology_step, job_meta
):
    mock_trigger_queue = mocker.patch("maskhub.jobs.enqueue_or_trigger")

    trigger_measurement_data_parsing(metrology_data)

    mock_trigger_queue.assert_called()
    mock_trigger_queue.assert_any_call(
        function=process_metrology_data_json,
        name=ANY,
        message_body={
            "input_filename": metrology_data.filename,
            "metrology_data_id": metrology_data.id,
            "job_type": "App Storage",
            "target_model": "metrologydata",
        },
    )


def test_process_metrology_data_json_transforms_nan_to_none(metrology_data, mock_get_metrology_data_file_contents):
    mock_get_metrology_data_file_contents.return_value = BytesIO(r'{"foo": NaN}'.encode())

    process_metrology_data_json(metrology_data.filename, metrology_data.id)

    assert metrology_data.data == {"foo": None}
