import json
import pytest
from flask import url_for
from maskhub import models, storage
from urllib.parse import urlsplit


@pytest.fixture()
def form_data(measurement):
    return {
        "obj_name": "measurement",
        "obj_id": measurement.id,
        "function_name": "device_group_column_mean",
        "parameters": json.dumps({"col_name": "wavelength_m"}),
    }


def test_trigger_analyze_form(aclient, measurement, form_data):
    form_data["trigger"] = True
    response = aclient.post(url_for("frontend.analyze_data_form"), data=form_data)

    assert response.status_code == 302
    assert urlsplit(response.location).path == f"/measurements/{measurement.id}"
    analysis = models.Analysis.query.one()
    assert analysis.supplementary_plots == {'Column_Histogram': 'supplementary_plots/Column_Histogram.png'}
    assert storage.get_analysis_file(analysis, "analysis.json").read()
    assert storage.get_analysis_file(analysis, "report_contents.xlsx").read()
    assert storage.get_analysis_file(analysis, "supplementary_plots/Column_Histogram.png").read()
    assert analysis.has_report

    report_response = aclient.get(url_for("frontend.analysis_report", analysis_id=analysis.id))
    assert report_response.data == b'excel_contents'


def test_cancel_analyze_form(aclient, measurement, form_data):
    form_data["cancel"] = True
    response = aclient.post(url_for("frontend.analyze_data_form"), data=form_data)

    assert response.status_code == 302
    assert urlsplit(response.location).path == f"/measurements/{measurement.id}"
    assert models.Analysis.query.one_or_none() is None


def test_get_default_args(aclient):
    request_params = {
        "obj_name": "measurement",
        "function_name": "device_group_column_mean",
    }
    response = aclient.get(
        url_for("frontend.get_default_args_for_analysis_function", **request_params)
    )

    assert response.status_code == 200
    assert json.loads(response.data) == {"col_name": "", "device_group_names": []}
