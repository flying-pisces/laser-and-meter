import pytest
import zipfile
import io
import json
from flask import url_for


def test_serialize(aclient, measurement, mocker):
    """Test that serializing a mask works as intended"""
    mocker.patch(
        "maskhub.entities.measurement.load.download_from_s3", return_value=io.BytesIO()
    ).start()
    url = url_for("frontend.download_stream", model="mask", obj_id=1)
    response = aclient.get(url)
    assert response.status == "200 OK"

    # Load the zipfile and check that it is valid
    z = zipfile.ZipFile(io.BytesIO(response.data))
    assert z.testzip() is None

    # Check that some expected files are in the file list
    filenames = z.namelist()
    assert "mask/1.json" in filenames
    assert "measurement/1.json" in filenames

    # Read out the JSON for the mask
    data = json.loads(z.read("mask/1.json"))
    assert data["name"] == "testmask"

    # Read out the JSON for a measurement
    data = json.loads(z.read("measurement/1.json"))


@pytest.mark.parametrize(
    "model", ["project", "mask", "lot", "wafer", "die", "measurement", "run"]
)
def test_download_various_models(aclient, measurement, model, mocker):
    """Try downloading all sorts of different models"""
    mocker.patch(
        "maskhub.entities.measurement.load.download_from_s3", return_value=io.BytesIO()
    ).start()
    url = url_for("frontend.download_stream", model=model, obj_id=1)
    response = aclient.get(url)
    z = zipfile.ZipFile(io.BytesIO(response.data))
    assert z.testzip() is None
