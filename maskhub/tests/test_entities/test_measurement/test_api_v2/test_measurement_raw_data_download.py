from flask import url_for


def test_measurement_raw_data_download(aclient, measurement, spectrum_copy):
    response = aclient.get(url_for("apiv2.measurement_raw", id=measurement.id))
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "octet-stream"
    assert "attachment; filename=" in response.headers["Content-Disposition"]
    expected_content = spectrum_copy.read()
    assert response.data == expected_content
