import base64
import pytest
from io import BytesIO
from PIL import Image
from flask import url_for
from maskhub import models


def test_get_analysis_plot_encoding(aclient, measurement_analysis):
    analysis = models.Analysis.query.first()

    response = aclient.get(f"/api/v2/analysis/{analysis.id}")
    assert response.status_code == 200
    _validate_analysis_result(response.json)


def test_get_analysis_without_supplementary_plots(aclient, measurement_analysis):
    analysis = models.Analysis.query.first()

    analysis.supplementary_plots = {}
    models.db.session.add(analysis)
    models.db.session.commit()

    response = aclient.get(f"/api/v2/analysis/{analysis.id}")
    assert response.status_code == 200
    _validate_analysis_result(response.json)


def test_get_analysis_with_bad_id(aclient):
    response = aclient.get(f"/api/v2/analysis/{9999}")
    assert response.status_code == 404


@pytest.mark.parametrize(
    "flag",
    [
        pytest.param("por", id="mark_por"),
        pytest.param("bad", id="mark_bad"),
        pytest.param("clear", id="clear_flags"),
    ],
)
def test_analysis_mark_flags(aclient, flag, measurement_analysis):
    analysis = models.Analysis.query.first()
    if flag != "bad":
        analysis.is_bad = True
    if flag != "por":
        analysis.is_por = True

    models.db.session.add(analysis)
    models.db.session.commit()
    data = {"ids": [analysis.id], "flag": flag}
    response = aclient.put(url_for("apiv2.analysis_mark_flags"), data=data)
    assert response.status_code == 200
    if flag != "bad":
        assert analysis.is_bad is False
    if flag != "por":
        assert analysis.is_por is False


@pytest.mark.parametrize(
    "flag, ids",
    [
        pytest.param("dummy", [1], id="invalid_flag"),
        pytest.param("bad", [2], id="ids_not_found_in_database"),
    ],
)
def test_unsuccessful_analysis_mark_flags(aclient, flag, ids, measurement_analysis):
    response = aclient.put(
        url_for("apiv2.analysis_mark_flags"), data={"ids": ids, "flag": flag}
    )
    assert response.status_code == 400


def _validate_analysis_result(response_dictionary: dict) -> None:
    assert isinstance(response_dictionary, dict)
    assert "plots" in response_dictionary
    assert "Summary" in response_dictionary["plots"]

    for key in response_dictionary["supplementary_plots"]:
        assert key in response_dictionary["plots"]

    for binary in response_dictionary["plots"].values():
        image = Image.open(BytesIO(base64.b64decode(binary)))
        image.close()
