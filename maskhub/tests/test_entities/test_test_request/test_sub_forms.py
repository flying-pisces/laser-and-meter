import pytest
from maskhub.entities.test_request.configuration import (
    standard_test_goals,
    standard_test_types
)
from maskhub.entities.test_request.sub_forms import (
    DieTestDetailsForm,
    ONLY_ONE_OF_STANDARD_TEST_CUSTOM_DEVICE_GROUP_PERMITTED_MESSAGE,
    TestDetailsForm,
    TestMaterialForm,
)

lot_required_message = "A lot ID is required."
lot_description_required_message = (
    "Please provide an exhaustive description for the lot"
)
wafer_id_greater_than_30_characters_message = (
    "Wafer IDs cannot be greater than 30 characters."
)
custom_temperatures_error_message = (
    "Not a valid text of comma-separated floats (example: 1.0, 2.0, 3)"
)


@pytest.mark.parametrize(
    "temperatures, message",
    [
        pytest.param("a", custom_temperatures_error_message, id="single_string"),
        pytest.param(
            "a, b, c", custom_temperatures_error_message, id="multiple_strings"
        ),
        pytest.param("2.3", None, id="single_float"),
        pytest.param("1.5, 2, 5, 3.2", None, id="multiple_floats"),
    ],
    ids=lambda data: data[0],
)
def test_invalid_custom_temperatures(app, mask_with_wafer, temperatures, message):
    form = DieTestDetailsForm(custom_device_list=[], custom_temperatures=temperatures)
    form.set_test_request(mask_with_wafer)
    form.validate()
    expected_temp_error = [message] if message else None
    assert form.errors.get("custom_temperatures") == expected_temp_error


@pytest.mark.parametrize(
    "lot_description,message",
    [
        pytest.param(None, lot_description_required_message, id="unset"),
        pytest.param("", lot_description_required_message, id="empty"),
    ],
    ids=lambda data: data[0],
)
def test_lot_description_is_required_in_material(
    app, ignored_csrf, mask_with_wafer, lot_description, message
):
    form = TestMaterialForm(
        lot_description=lot_description, wafer_id="WAFERABCDEF123", fab_id="C"
    )
    form.set_test_request(mask_with_wafer)
    form.validate()

    assert "lot_description" in form.errors
    assert form.errors["lot_description"] == [lot_description_required_message]


@pytest.mark.parametrize(
    "standard_device_list,custom_device_list",
    [
        pytest.param(None, "c", id="custom_device_groups_with_no_standard_test_selected"),
        pytest.param("s", None, id="standard_test_with_no_custom_device_groups_selected"),
        pytest.param(None, None, id="neither_standard_test_or_custom_device_groups_selected")
    ],
)
def test_test_details_form_success(app, ignored_csrf, mocker, mask_with_wafer, custom_device_list, standard_device_list):
    mocker.patch("maskhub.forms.custom_fields.select_field_dropdown.SelectFieldDropdown.pre_validate")
    form = TestDetailsForm(
        test_type=standard_test_types[1].test_type,
        test_subtype=standard_test_types[1].test_subtypes[1],
        test_goal=standard_test_goals[1].test_goal,
        standard_device_list=standard_device_list,
        custom_device_list=custom_device_list
    )
    form.set_test_request(mask_with_wafer)
    form.validate()

    assert not form.errors


def test_test_details_form_errors(app, ignored_csrf, mocker, mask_with_wafer):
    mocker.patch("maskhub.forms.custom_fields.select_field_dropdown.SelectFieldDropdown.pre_validate")
    form = TestDetailsForm(
        test_type=standard_test_types[1].test_type,
        test_subtype=standard_test_types[1].test_subtypes[1],
        test_goal=standard_test_goals[1].test_goal,
        standard_device_list="s",
        custom_device_list="c"
    )
    form.set_test_request(mask_with_wafer)
    form.validate()

    assert form.errors
    assert form.errors["standard_device_list"] == [ONLY_ONE_OF_STANDARD_TEST_CUSTOM_DEVICE_GROUP_PERMITTED_MESSAGE]
    assert form.errors["custom_device_list"] == [ONLY_ONE_OF_STANDARD_TEST_CUSTOM_DEVICE_GROUP_PERMITTED_MESSAGE]
