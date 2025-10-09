from flask import url_for


def test_analysis_model_mapping_functions(aclient):
    response = aclient.get(url_for("apiv2.analysis_model_mapping_functions", target_model="die"))
    assert response.status_code == 200
    assert len(response.json) > 1

    response = aclient.get(url_for("apiv2.analysis_model_mapping_functions", target_model="measurement"))
    assert response.status_code == 200
    assert len(response.json) > 1


def test_analysis_model_mapping_functions_bad_request(aclient):
    response = aclient.get(url_for("apiv2.analysis_model_mapping_functions", target_model="NON_EXISTING_MODEL"))
    assert response.status_code == 400
