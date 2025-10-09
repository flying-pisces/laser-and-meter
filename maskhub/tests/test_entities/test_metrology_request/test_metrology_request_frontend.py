import json
import tempfile
from pathlib import Path
from unittest.mock import sentinel, ANY

import pytest
from PIL import Image
from flask import url_for

from maskhub import models
from maskhub.entities.metrology_request.frontend import (
    download_metrology_data_json_frontend,
    display_metrology_data_image_frontend,
    download_metrology_data_other_frontend,
    get_html_to_display_metrology_data_image,
    _replace_extension_with_jpeg,
)


@pytest.fixture
def local_storage_directory(app):
    with tempfile.TemporaryDirectory() as temp_directory:
        app.config["STORAGE"] = temp_directory
        yield Path(temp_directory)


@pytest.fixture
def given_local_file(local_storage_directory):
    def make_local_file(path: str, content: bytes):
        full_path = local_storage_directory.joinpath(path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(content)

    return make_local_file


@pytest.fixture
def json_file(local_storage_directory, given_local_file):
    filename = "myfile.json"
    this_json = {"a": 1, "b": 2}

    given_local_file(filename, json.dumps(this_json).encode())

    return str(local_storage_directory / filename)


@pytest.fixture
def jpeg_file(local_storage_directory, given_local_file):
    filename = "metrology_data/1/img_1.jpg"
    given_local_file("metrology_data/1/unused.jpg", "unused".encode())

    img = Image.new(mode="RGB", size=(2, 2))
    img.save(local_storage_directory / filename)

    return str(local_storage_directory / filename)


@pytest.fixture
def other_file(local_storage_directory, given_local_file):
    filename = "myfile.txt"
    this_file = "random text"

    given_local_file(filename, json.dumps(this_file).encode())

    return str(local_storage_directory / filename)


@pytest.fixture
def mock_send_file(mocker):
    return mocker.patch("maskhub.entities.metrology_request.frontend.send_file")


@pytest.fixture
def mock_get_metrology_data_json(mocker):
    return mocker.patch("maskhub.entities.metrology_request.frontend.get_metrology_data_json")


@pytest.fixture
def mock_get_metrology_data_file_contents(mocker):
    return mocker.patch(
        "maskhub.entities.metrology_request.frontend.get_metrology_data_file_contents"
    )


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
def metrology_data(aclient, metrology_step):
    metrology_data = dict(
        filename="TBD",
        metrology_step_id=metrology_step.id,
    )
    response = aclient.post(url_for("apiv2.metrologydata"), data=metrology_data)
    return models.MetrologyData.query.get(response.json["id"])


def test_replacing_file_extension_with_jpeg():
    input_file = "/path/to/random/image.bmp"
    expected_output = "/path/to/random/image.jpg"

    actual_output = _replace_extension_with_jpeg(input_file)

    assert expected_output == actual_output


def test_download_json(
    json_file, mock_send_file, mock_get_metrology_data_json, metrology_data
):
    metrology_data.filename = json_file
    mock_get_metrology_data_json.return_value = sentinel.json

    _ = download_metrology_data_json_frontend(metrology_data.id)

    mock_get_metrology_data_json.assert_called_once_with(metrology_data.id)
    mock_send_file.assert_called_once_with(
        sentinel.json,
        as_attachment=True,
        download_name=f"metrologydata_{metrology_data.id}.json",
        mimetype="application/json",
    )


def test_display_image_jpeg(jpeg_file, mock_send_file, metrology_data):
    metrology_data.filename = jpeg_file
    mock_get_metrology_data_json.return_value = sentinel.json

    _ = display_metrology_data_image_frontend(metrology_data.id)

    mock_send_file.assert_called_once_with(
        ANY, as_attachment=False, download_name="img_1.jpg", mimetype="image/jpeg"
    )


def test_display_image_other(
    other_file, mock_get_metrology_data_file_contents, mock_send_file, metrology_data
):
    metrology_data.filename = other_file

    _ = download_metrology_data_other_frontend(metrology_data.id)

    mock_get_metrology_data_file_contents.assert_called_once_with(
        metrology_data.filename
    )
    mock_send_file.assert_called_once_with(
        ANY, as_attachment=True, download_name="myfile.txt", mimetype="text/plain"
    )


def test_html_to_display_image(app):
    metrology_data_id = 1
    expected_html = (
        f"""<img src="/metrologyrequest/{metrology_data_id}/"""
        """metrologyrequest_send_image" style="width:100%;">"""
    )
    assert get_html_to_display_metrology_data_image(metrology_data_id) == expected_html
