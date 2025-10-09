import pytest
from dataclasses import dataclass
from flask import url_for
from wtforms import ValidationError
from maskhub import models
from maskhub.entities.test_setting.frontend import _validate_test_setting_structure


@pytest.fixture()
def test_setting_form(test_setting, ignored_csrf):
    """Returns a form as a dict from a test setting"""
    return {
        "name": f"Copy of {test_setting.name}",
        "description": test_setting.description,
        "test_method_id": test_setting.test_method_id,
        "test_setting": test_setting.test_setting,
        "is_ready_for_test": test_setting.is_ready_for_test,
        "test_time_multiplier": 1,
    }


def test_create_new_test_setting(aclient, test_setting_form):
    assert models.TestSetting.query.count() == 1
    response = aclient.post(url_for("frontend.testsetting_new"), data=test_setting_form)
    assert response.status_code == 302
    assert models.TestSetting.query.count() == 2


@dataclass
class TestSettingField:
    data: dict | str


@pytest.mark.parametrize(
    "test_setting, error_message",
    [
        pytest.param(
            TestSettingField(data={"This is not a json"}),
            "Test setting is not in a proper key-value dictionary, please re-enter settings. i.e. "
            "{'parameter name':{'value': val, 'units': 'units name'}}",
            id="invalid_not_json",
        ),
        pytest.param(
            TestSettingField(data={"wavelength": 1500}),
            "The wavelength parameters value must be a valid dictionary not 1500",
            id="invalid_value_not_dict",
        ),
        pytest.param(
            TestSettingField(data={"wavelength_step": {"something": 1000}}),
            "The 'wavelength_step' parameter needs both 'value' and 'units' keys. "
            "It should only have these keys. i.e {'parameter name':{'value': val, 'units': 'units name'}}",
            id="invalid_value_form",
        ),
        pytest.param(
            TestSettingField(data={"range": {"value": 10, "units": 10}}),
            "The units for 'range' were inputted as 10. Units must be a string",
            id="invalid_units_not_string",
        ),
        pytest.param(
            TestSettingField(
                data={"sweep_power": {"value": 0, "units": "db", "extra": False}}
            ),
            "The 'sweep_power' parameter cannot have more keys than just units and value.",
            id="invalid_too_many_keys_in_value",
        ),
    ],
)
def test_test_setting_validation(aclient, test_setting, error_message):
    with pytest.raises(ValidationError, match=error_message):
        _validate_test_setting_structure(None, test_setting)


def test_edits_test_request(aclient, test_setting, ignored_csrf, database):
    changed = {
        "name": test_setting.name,
        "description": "This is a changed description",
        "test_method_id": test_setting.test_method_id,
        "test_setting": test_setting.test_setting,
        "is_ready_for_test": test_setting.is_ready_for_test,
    }
    response = aclient.post(
        url_for("frontend.testsetting_edit_form", testsetting_id=test_setting.id),
        data=changed,
    )
    assert response.status_code == 302
    after = models.TestSetting.query.one()
    assert after.id == test_setting.id
    assert after.name == test_setting.name
    assert after.description == "This is a changed description"
    assert after.test_method == test_setting.test_method
    assert after.test_setting == test_setting.test_setting
    assert not database.session.dirty


def test_shows_copy_test_setting(aclient, database, test_setting):
    assert models.TestSetting.query.count() == 1
    response = aclient.get(f"/testsettings/{test_setting.id}/copy")

    assert response.status_code == 200


def test_shows_test_setting(aclient, database, test_setting):
    response = aclient.get(f"/testsettings/{test_setting.id}")

    assert response.status_code == 200
    html = response.data.decode("utf-8")
    assert f"{test_setting.name}" in html


def test_shows_test_setting_device_groups(aclient, database, test_setting):
    response = aclient.get(f"/testsettings/{test_setting.id}/devicegroups")

    assert response.status_code == 200
    html = response.data.decode("utf-8")
    assert f"{test_setting.name}" in html


def test_shows_test_setting_search(aclient, database, test_setting):
    response = aclient.get("/testsetting/search")

    assert response.status_code == 200
    html = response.data.decode("utf-8")
    assert f"{test_setting.name}" in html
    assert f"{test_setting.description}" in html
    assert f"{test_setting.id}" in html
