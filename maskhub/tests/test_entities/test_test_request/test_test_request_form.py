from copy import deepcopy

from werkzeug.datastructures import ImmutableMultiDict

from maskhub.entities.test_request.test_request_definition import TestRequestMask
from maskhub.entities.test_request.test_request_form import (
    build_test_request_form,
    InitialTestRequestForm,
)


def test_is_compatible_with_wafer_data_in_db_entries(wafer_form_data, ignored_csrf):
    form = build_test_request_form(deepcopy(wafer_form_data))

    assert form.data["overview"] == wafer_form_data["overview"]
    assert form.data["test_details"] == wafer_form_data["test_details"]
    for k in form.data["material_details"].keys():
        if k not in ["arrival", "fab_id", "lot_description", "lot_id", "tracking_id", "wafer_id"]:
            assert form.data["material_details"][k] == wafer_form_data["material_details"][k]

    form.validate()
    assert form.errors == {}


def test_is_compatible_with_die_data_in_db_entries(die_form_data, ignored_csrf):
    form = build_test_request_form(deepcopy(die_form_data))

    assert form.data["overview"] == die_form_data["overview"]
    assert form.data["test_details"] == die_form_data["test_details"]
    for k in form.data["material_details"].keys():
        if k not in ["arrival", "fab_id", "lot_description", "lot_id", "tracking_id", "wafer_id"]:
            assert form.data["material_details"][k] == die_form_data["material_details"][k]

    form.validate()
    assert form.errors == {}


def test_is_compatible_with_data_in_db_entries_without_wafer(form_data_without_wafer, ignored_csrf):
    form = build_test_request_form(deepcopy(form_data_without_wafer))

    assert form.data["overview"] == form_data_without_wafer["overview"]
    assert form.data["test_details"] == form_data_without_wafer["test_details"]
    for k in form.data["material_details"].keys():
        if k not in ["arrival", "fab_id", "lot_description", "lot_id", "tracking_id", "wafer_id"]:
            assert form.data["material_details"][k] == form_data_without_wafer["material_details"][k]

    form.validate()
    assert form.errors == {}


def test_loads_form_with_flattened_data(app, mask_with_wafer):
    test_type = "Wafer"
    arrival_date = None

    form = build_test_request_form(
        ImmutableMultiDict(
            {
                "test_type": test_type,
                "material_details-mask_id": mask_with_wafer.id,
                "overview-arrival": arrival_date,
            }
        )
    )

    form_data = form.data
    assert form_data["test_type"] == test_type
    assert form_data["overview"]["mask_id"] == mask_with_wafer.id


def test_loads_from_minimal_data(app, mask_with_wafer):
    test_type = "Die"

    form = build_test_request_form(
        {
            "test_type": "Die",
            "material": {
                "mask_id": mask_with_wafer.id,
            },
        }
    )

    form_data = form.data
    assert form_data["overview"]["mask_id"] == mask_with_wafer.id
    assert form_data["test_type"] == test_type


def test_wafer_form_hides_temperature_inputs(wafer_form_data):
    form = build_test_request_form(wafer_form_data)

    default_html = "\n".join(field() for field in form.test_details)

    assert "preset_temperatures" not in default_html
    assert "custom_temperatures" not in default_html


def test_wafer_form_hides_chip_input(wafer_form_data):
    form = build_test_request_form(wafer_form_data)

    default_html = "\n".join(field() for field in form.material_details)

    assert "mask_mes_id" not in default_html


def test_shows_wafer_map_if_defined(die_form_data):
    form = build_test_request_form(die_form_data)

    default_html = "\n".join(field() for field in form.material_details)

    assert "material_details-die_count" not in default_html
    assert "material_details-die_selection" in default_html
    assert "material_details-die_size" in default_html
    assert "material_details-die_offset" in default_html
    assert "material_details-dies" in default_html


def test_hides_wafer_map_if_not_defined(form_data_without_wafer):
    form = build_test_request_form(form_data_without_wafer)

    default_html = "\n".join(field() for field in form.material_details)

    assert "material_details-die_count" in default_html
    assert "material_details-die_selection" not in default_html
    assert "material_details-die_size" not in default_html
    assert "material_details-die_offset" not in default_html
    assert "material_details-dies" not in default_html


def test_forces_wafer_test_if_there_is_no_wafer_map(form_data_without_wafer):
    form_data_without_wafer["test_type"] = "Wafer"

    form = build_test_request_form(form_data_without_wafer)

    assert form.data["test_type"] == "Die"


def test_initial_test_request_form(app):
    supported_tests = [
        TestRequestMask(
            id=1,
            name="Mask1",
            project_name="Project1",
            tegs=[],
            testsite=None,
        ),
        TestRequestMask(
            id=2,
            name="Mask2",
            project_name="Project1",
            tegs=[],
            testsite=None,
        ),
        TestRequestMask(
            id=3,
            name="Mask1",
            project_name="Project2",
            tegs=[],
            testsite=None,
        ),
    ]

    form = InitialTestRequestForm(supported_tests)

    assert form.mask_id.choices == [
        (1, "Project1 - Mask1"),
        (2, "Project1 - Mask2"),
        (3, "Project2 - Mask1"),
    ]
