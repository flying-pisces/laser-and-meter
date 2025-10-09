import json
from io import BytesIO
from pathlib import Path
from PIL import Image
import pytest
import tempfile
from unittest.mock import ANY

from flask import current_app, url_for

from maskhub import models
from maskhub.lambdas.app_storage.process_metrology_data_image import lambda_handler
from maskhub.entities.metrology_request.metrology_data import (
    trigger_measurement_data_parsing,
    process_metrology_data_image,
)
from maskhub.models import CloudJobType
from maskhub.storage import get_metrology_data_jpg


@pytest.fixture
def local_storage_directory(app):
    with tempfile.TemporaryDirectory() as temp_directory:
        app.config["FILE_STORAGE"] = temp_directory
        app.config["S3_BUCKET"] = "ignored"
        yield Path(temp_directory)


@pytest.fixture
def image_filepath(local_storage_directory):
    img = Image.new("RGB", (20, 20))

    name = local_storage_directory.joinpath("test.tiff")
    img.save(name, format="TIFF")

    return str(name)


@pytest.fixture(scope="function")
def metrology_station(aclient):
    metrology_station = dict(
        name="STN01",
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
def metrology_data(aclient, metrology_step, image_filepath, mock_metrology_s3):
    metrology_data = dict(
        filename=image_filepath,
        metrology_step_id=metrology_step.id,
    )
    response = aclient.post(url_for("apiv2.metrologydata"), data=metrology_data)
    return models.MetrologyData.query.get(response.json["id"])


@pytest.fixture
def job_meta(cloud_job, metrology_step, metrology_data):
    return {
        "function_name": "store_metrology_data_image",
        "input_filename": metrology_data.filename,
        "station": metrology_step.station_name,
        "metrology_data_id": metrology_data.id,
        "target_model": models.MetrologyData.model_name,
        "job_type": CloudJobType.storage.value,
        "job_id": cloud_job.id,
    }


def test_trigger_queue_with_function(
    mocker, database, metrology_data, image_filepath, job_meta
):
    mock_trigger_queue = mocker.patch("maskhub.jobs.enqueue_or_trigger")

    trigger_measurement_data_parsing(metrology_data)

    mock_trigger_queue.assert_called()
    mock_trigger_queue.assert_any_call(
        function=process_metrology_data_image,
        name=ANY,
        message_body={
            "metrology_data_id": metrology_data.id,
            "input_filename": metrology_data.filename,
            "job_type": "App Storage",
            "target_model": "metrologydata",
        },
    )


def test_run_lambda(app, mocker, metrology_data, job_meta):
    mocker.patch("maskhub.lambdas.get_lambda_context", current_app.app_context)
    mocker.patch("maskhub.models.db.engine.dispose")
    mocker.patch(
        "maskhub.entities.metrology_request.metrology_data.get_metrology_data_file_contents",
        side_effect=lambda file: BytesIO(open(file, "rb").read()),
    )

    event = {"Records": [{"body": json.dumps(job_meta)}]}
    lambda_handler(event, None)

    new_metrology_data = models.MetrologyData.query.get(1)
    assert get_metrology_data_jpg(new_metrology_data.id)
