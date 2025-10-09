import pytest
from flask import url_for
from maskhub import models
from tests import TEST_DATA_PATH


@pytest.fixture()
def valid_analysis_form_data():
    return {
        "function_name": "test_analysis_function_via_post",
        "software_name": "pytest-maskhub",
        "version": "0.0.1",
        "target_model_name": models.DataSet.model_name,
        "target_model_id": 1,
        "parameters": '{"a": 1, "b": 2}',
        "result": '{"output": {"loss_mdb": 0.5}, "meta": {"execution_flags": ["API Analysis"]}}',
        "files": [(TEST_DATA_PATH / "analysis_images/summary_plot.png", "summary_plot")],
    }


def test_successful_analysis_post(aclient, dataset, valid_analysis_form_data):
    assert models.Analysis.query.count() == 0

    response = aclient.post(url_for("apiv2.analysis"), data=valid_analysis_form_data)
    assert response.status_code == 200
    assert models.Analysis.query.count() == 1

    analysis = models.Analysis.query.get(response.json["id"])
    assert analysis.is_api_submission is True
    assert analysis.software_name == "pytest-maskhub"
    assert analysis.version == "0.0.1"


@pytest.mark.parametrize(
    "update_key, update_value, error",
    [
        pytest.param("software_name", "", "You must provide a software name if", id="missing_software_name_when_version_provided"),
        pytest.param("version", "", "You must provide a software version if", id="missing_version_when_software_name_provided"),
        pytest.param("target_model_name", "Dummy", "LookupError", id="invalid_target_model_name_lookup"),
        pytest.param("target_model_id", "9999", "LookupError", id="invalid_target_model_id_lookup"),
        pytest.param(
            "files",
            [(TEST_DATA_PATH / "analysis_images/summary_plot.png", "summary_plot")] * 2,
            "Multiple summary_plot files found",
            id="duplicate_summary_plot_files",
        ),
        pytest.param(
            "files",
            [(TEST_DATA_PATH / "analysis_images/summary_plot.png", "dummy_name")],
            "A file named summary_plot is required",
            id="missing_summary_plot_filename",
        ),
        pytest.param("result", '{"dummy_key": "dummy_value"}', "TypeError: AnalysisFunctionOutput", id="malformed_result_payload"),
    ],
)
def test_unsuccessful_analysis_post(aclient, update_key, update_value, error, dataset, valid_analysis_form_data):
    valid_analysis_form_data[update_key] = update_value
    response = aclient.post(url_for("apiv2.analysis"), data=valid_analysis_form_data)
    assert response.status_code == 400
    assert error in response.text
