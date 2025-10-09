import io
from flask import url_for
from maskhub import models
from maskhub.entities.measurement.load import get_measurement_data
from maskhub.entities.measurement.parse import parse
from tests import TEST_DATA_PATH


def test_upload(aclient, mask):
    """Test an upload"""
    post_data = dict(gds=(open(TEST_DATA_PATH / "example.gds", "rb"), "example.gds"))
    upload = aclient.post(url_for("apiv2.mask_gds", id=mask.id), data=post_data)
    assert upload.status_code == 200


def test_upload_measurement(aclient, die, device, run, spectrum, spectrum_copy, mocker):
    """Test upload a measurement"""
    # Post a spectrum into the API
    post_data = dict(
        type="spectrum",
        parents=[],
        children=[],
        data=(spectrum, "spectrum.json"),
        die_id=1,
        device_id=1,
        run_id=run.id,
    )
    mock_thumbnail_trigger = mocker.patch("maskhub.entities.measurement.process.trigger_render_measurement_thumbnail")
    response = aclient.post(url_for("apiv2.measurements"), data=post_data)
    measurement_id = response.json["id"]

    # check relationships are loaded
    assert "run" in response.json

    # Get back the JSON representation
    get_data = aclient.get(url_for("apiv2.measurement_data", id=measurement_id))

    # Check that the response was 200
    assert response.status_code == 200
    assert get_data.status_code == 200
    mock_thumbnail_trigger.assert_called_once()

    # Check that the content stored in the file system is the same
    measurement = models.Measurement.query.get(measurement_id)
    assert measurement.size > 0

    data_in = parse(spectrum_copy)["data"]
    data_out = get_measurement_data(measurement)
    data_matches = data_in == data_out  # Do not use pytest's assertion on the full data because it is too big
    assert data_matches


def test_measurement_hash(aclient, die, device, run, spectrum, mocker):
    """Tests if the same measurement is uploaded twice, the API will throw an error"""

    def _get_memory_data():
        """Way to get the in-memory spectrum data more than once"""
        raw_data = spectrum.getvalue()
        meta = io.BytesIO()
        meta.write(raw_data)
        meta.seek(0)
        return meta

    # Post a spectrum into the API
    post_data = dict(
        type="spectrum",
        parents=[],
        children=[],
        data=(_get_memory_data(), "spectrum.json"),
        die_id=1,
        device_id=1,
        run_id=run.id,
    )
    mock_thumbnail_trigger = mocker.patch("maskhub.entities.measurement.process.trigger_render_measurement_thumbnail")
    response = aclient.post(url_for("apiv2.measurements"), data=post_data)

    # Try posting the same data again - needs to be re-initialized
    post_data = dict(
        type="spectrum",
        parents=[],
        children=[],
        data=(_get_memory_data(), "spectrum.json"),
        die_id=1,
        device_id=1,
        run_id=run.id,
    )
    duplicate_response = aclient.post(url_for("apiv2.measurements"), data=post_data)

    # Check that the first measurement response was 200 and second was 409
    assert response.status_code == 200
    assert duplicate_response.status_code == 409
    mock_thumbnail_trigger.assert_called_once()
    assert duplicate_response.json["message"]["error"] == "found duplicate measurement record in database"
    assert duplicate_response.json["message"]["duplicate_measurement_id"] == response.json["id"]


def test_device_search(aclient, device):
    found = aclient.get(url_for("apiv2.devices", cell_name=device.cell.name, x=device.x)).json
    assert found[0]["id"] == device.id
    assert found[0]["transform_relative"] == [1.0, 2.0, 3.0, 4.0, 5555.5, 6666.6]


def test_find_teststation(aclient, teststation):
    """Test getting a teststation by name"""
    response = aclient.get(url_for("apiv2.teststations", name="teststation_1"))
    teststations = response.json
    assert len(teststations) == 1
    assert teststations[0]["name"] == "teststation_1"
