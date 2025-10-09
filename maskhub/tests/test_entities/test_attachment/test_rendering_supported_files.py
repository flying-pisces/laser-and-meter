import io
import json
import pytest
from flask import url_for
from maskhub import models
from maskhub.entities.attachment.parse import (
    attempt_to_load_json_data,
    get_image,
    convert_image_to_jpeg
)
from PIL import Image


def test_json_card_loads_data_correctly(mask_attachment, sample_json):
    data = attempt_to_load_json_data(mask_attachment)
    sample_json.seek(0)
    assert data["json_data"] == json.loads(sample_json.read().decode())


def test_json_card_returns_empty_dict_for_invalid_format(project_attachment):
    data = attempt_to_load_json_data(project_attachment)
    assert not data
    assert not data.keys()


def test_image_card_empty_for_invalid_format(mask_attachment):
    assert not get_image(mask_attachment.id)


@pytest.mark.parametrize(
    "format_",
    [
        pytest.param("BMP", id="bitmap"),
        pytest.param("PNG", id="png"),
        pytest.param("TIFF", id="tiff"),
        pytest.param("GIF", id="gif"),
    ],
    ids=lambda data: data[0],
)
def test_various_image_formats_get_converted_correctly(aclient, format_):
    image_io = _create_image(format_)
    jpeg_converted = convert_image_to_jpeg(image_io)
    assert Image.open(jpeg_converted).format == "JPEG"


def test_image_rendered_correctly(aclient, project):
    data = {
        "target_model_name": models.Project.model_name,
        "target_model_id": project.id,
        "name": "name",
        "meta": "{}",
        "files": [(_create_image("PNG"), "sample.png")],
    }
    response = aclient.post(url_for("apiv2.attachments"), data=data)
    assert response.status_code == 200
    send_file_response = get_image(models.Attachment.query.one().id)
    assert send_file_response.status_code == 200
    assert send_file_response.mimetype == "image/jpeg"


def _create_image(format: int) -> io.BytesIO:
    image = Image.new("RGB", (100, 100), color="blue")
    image_io = io.BytesIO()
    image.save(image_io, format=format)
    image_io.seek(0)
    return image_io
