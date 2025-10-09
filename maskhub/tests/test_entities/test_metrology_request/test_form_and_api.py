import ast
import datetime
import json

from flask import url_for
import pytest

from maskhub import models


@pytest.fixture
def populate_stations(aclient):
    examples = [
        {"name": "VSE01"},
        {"name": "AFM01"},
        {"name": "MCT01"},
    ]

    for example in examples:
        aclient.post("/api/v2/metrologystations/", data=example)


@pytest.fixture(autouse=True)
def clear_metrology_requests(database):
    database.session.query(models.MetrologyRequest).delete()
    database.session.commit()
    yield


@pytest.fixture
def mock_trigger_lambda(mocker):
    return mocker.patch(
        "maskhub.entities.metrology_request.post_metrology_request.trigger_measurement_data_parsing"
    )


def test_empty_api_form_displays_all_key_errors(aclient, app):
    data = {"JSON": json.dumps({})}

    response = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data
    )
    assert response.status_code == 400
    assert ast.literal_eval(response.json['message']) == [
        "Error: expected key request_name",
        "Error: expected key wafer_ids",
        "Error: expected key chip_ids",
        "Error: expected key priority",
        "Error: expected key process_type",
        "Error: expected key material_size",
        "Error: expected key project_id",
        "Error: expected key program",
        "Error: expected key requested_completion_date",
        "Error: expected key status_code",
        "Error: expected key steps",
    ]


def test_empty_api_form_displays_value_errors(aclient):
    form_dict = {
        "request_name": "",
        "wafer_ids": "",
        "chip_ids": "",
        "priority": "",
        "process_type": "",
        "material_size": "",
        "project_id": "",
        "program": "",
        "requested_completion_date": "01-01-2000",
        "status_code": "",
        "steps": [
            {"station_name": "FOO", "recipe": "", "instruction": "", "filenames": "", "json": "{}"},
            {"station_name": "BAR", "recipe": "", "instruction": "", "filenames": "", "json": "{}"}
        ],
        "update_existing_metrology_requests": True,
        "update_existing_metrology_steps": True,
        "update_existing_metrology_data": True
    }
    data = {"JSON": json.dumps(form_dict)}

    response = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data
    )

    assert response.status_code == 400
    assert ast.literal_eval(response.json['message']) == [
        'request_name cannot be empty',
        'wafer_ids cannot be empty',
        "priority must be 0 (high), 1 (med), or 2 (low)",
        'process_type must be one of the following: STO, BTO, OTHER, QCM, UNPROCESSED, SiN',
        'material_size must be one of the following: 300 mm, 12 in, 200 mm, 8 '
        'in, 150 mm, 6 in, 100 mm, 4 in, 76 mm, 3 in, 51 mm, 2 in, 25 mm, 1 '
        'in, 10 mm x 10 mm',
        "requested_completion_date must be empty (no completion date) or in the format YYYY-MM-DD",
        "status_code='' must be one of the following: Waiting For Wafer-Level "
        'Test, Waiting For Previous Test, Ready For Testing, In Progress, '
        'Completed, Moved out',
        "Step 0's station FOO is invalid",
        "Step 1's station BAR is invalid",
    ]


def test_empty_api_form_displays_value_errors_ctd(aclient, populate_stations):
    form_dict = {
        "request_name": "my request",
        "wafer_ids": "7digits, 11digitsssss, 13digitsssssss",
        "chip_ids": "abc, 1j",
        "priority": "1",
        "process_type": "BTO",
        "material_size": "300 mm",
        "project_id": "",
        "program": "",
        "requested_completion_date": "",
        "status_code": "Moved out",
        "steps": [
            {"station_name": "AFM01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"},
            {"station_name": "AFM01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"}
        ],
        "update_existing_metrology_requests": True,
        "update_existing_metrology_steps": True,
        "update_existing_metrology_data": True
    }
    data = {"JSON": json.dumps(form_dict)}

    response = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data
    )

    assert response.status_code == 400
    assert ast.literal_eval(response.json['message']) == [
        "wafer_id='7digits' must be 10 or 12 characters",
        "wafer_id='13digitsssssss' must be 10 or 12 characters",
        "chip_id='abc' is not castable to an int",
        "chip_id='1j' is not castable to an int",
    ]


def test_successful_api_submission(aclient, populate_stations, database):
    TWO_WAFER_IDS, FOUR_CHIP_IDS, TWO_STATIONS = 2, 4, 2
    form_dict = {
        "request_name": "my request",
        "wafer_ids": "aabbccddee, ffgghhiijj",
        "chip_ids": "1, 2, 3, 23498",
        "priority": "1",
        "process_type": "BTO",
        "material_size": "300 mm",
        "project_id": "",
        "program": "",
        "requested_completion_date": "",
        "status_code": "Moved out",
        "steps": [
            {"station_name": "AFM01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"},
            {"station_name": "MCT01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"}
        ],
    }
    data = {"JSON": json.dumps(form_dict)}

    response = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data
    )

    assert response.json == {"status": "ok"}
    assert response.status_code == 200
    assert database.session.query(models.MetrologyRequest).count() == TWO_WAFER_IDS * FOUR_CHIP_IDS
    assert database.session.query(models.MetrologyStep).count() == TWO_WAFER_IDS * FOUR_CHIP_IDS * TWO_STATIONS


def test_successful_form_submission(aclient, populate_stations, database):
    TWO_WAFER_IDS, FOUR_CHIP_IDS = 2, 4
    form_dict = {
        "request_name": "my request",
        "wafer_ids": "aaaaabbbbb, cccccddddd",
        "chip_ids": "1, 2, 3, 23498",
        "priority": "1",
        "process_type": "BTO",
        "material_size": "200 mm",
        "project_id": "",
        "program": "",
        "requested_completion_date": "1999-12-31",
        "status_code": "Moved out",
        "steps-0-station_name": "AFM01",
        "steps-0-recipe": "",
        "steps-0-instruction": "",
        "steps-0-filenames": "",
        "steps-0-json": "{}",
        "steps-1-station_name": "MCT01",
        "steps-1-recipe": "",
        "steps-1-instruction": "",
        "steps-1-filenames": "",
        "steps-1-json": "{}"
    }

    response = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        content_type='multipart/form-data',
        data=form_dict
    )

    assert response.json == {"status": "ok"}
    assert response.status_code == 200
    query = database.session.query(models.MetrologyRequest)
    assert query.count() == TWO_WAFER_IDS * FOUR_CHIP_IDS
    assert query.first().material_size == "200 mm (8 in)"
    assert query.first().requested_completion_date == datetime.datetime(1999, 12, 31, 0, 0)


def test_metrology_data_submission(aclient, mock_trigger_lambda, populate_stations, database):
    FOUR_FILES = 4
    form_dict = {
        "request_name": "my request",
        "wafer_ids": "abcdefghij",
        "chip_ids": "",
        "priority": "1",
        "process_type": "BTO",
        "material_size": "300 mm",
        "project_id": "",
        "program": "",
        "requested_completion_date": "",
        "status_code": "Moved out",
        "steps": [
            {"station_name": "AFM01", "recipe": "", "instruction": "", "filenames": "a.jpeg, b.txt", "json": "{}"},
            {"station_name": "MCT01", "recipe": "", "instruction": "", "filenames": "c.csv, d.xlsx", "json": "{}"}
        ],
    }
    data = {"JSON": json.dumps(form_dict)}

    response = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data
    )

    assert response.status_code == 200
    assert response.json == {"status": "ok"}
    assert mock_trigger_lambda.call_count == FOUR_FILES
    assert database.session.query(models.MetrologyData).count() == FOUR_FILES


def test_double_submission_works(aclient, populate_stations, database):
    ONE_WAFER, TWO_STEPS = 1, 2
    form_dict = {
        "request_name": "my request",
        "wafer_ids": "abcdefghij",
        "chip_ids": "",
        "priority": "1",
        "process_type": "BTO",
        "material_size": "300 mm",
        "project_id": "",
        "program": "",
        "requested_completion_date": "",
        "status_code": "Moved out",
        "steps": [
            {"station_name": "AFM01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"},
            {"station_name": "MCT01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"}
        ],
    }
    data = {"JSON": json.dumps(form_dict)}

    _ = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data
    )
    response = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data
    )

    assert response.status_code == 200
    assert database.session.query(models.MetrologyRequest).count() == ONE_WAFER
    assert database.session.query(models.MetrologyStep).count() == ONE_WAFER * TWO_STEPS


def test_double_submission_can_update_request_with_magic_flag(aclient, populate_stations, database):
    form_dict = {
        "request_name": "my request",
        "wafer_ids": "abcdefghij",
        "chip_ids": "",
        "priority": "1",
        "process_type": "BTO",
        "material_size": "300 mm",
        "project_id": "",
        "program": "",
        "requested_completion_date": "",
        "status_code": "Moved out",
        "steps": [
            {"station_name": "AFM01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"},
            {"station_name": "MCT01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"}
        ],
        "update_existing_metrology_requests": True
    }

    data1 = {"JSON": json.dumps(form_dict)}
    _ = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data1
    )

    form_dict['request_name'] = 'another request'
    data2 = {"JSON": json.dumps(form_dict)}
    _ = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data2
    )

    assert database.session.query(models.MetrologyRequest).get(1).request_name == 'another request'


def test_double_submission_can_update_step_with_magic_flags(aclient, populate_stations, database):
    ONE_WAFER_ID, ONE_CHIP, TWO_STEPS = 1, 1, 2
    form_dict = {
        "request_name": "my request",
        "wafer_ids": "abcdefghij",
        "chip_ids": "",
        "priority": "1",
        "process_type": "BTO",
        "material_size": "300 mm",
        "project_id": "",
        "program": "",
        "requested_completion_date": "",
        "status_code": "Moved out",
        "steps": [
            {"station_name": "AFM01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"},
            {"station_name": "MCT01", "recipe": "", "instruction": "", "filenames": "", "json": "{}"}
        ],
        "update_existing_metrology_steps": True
    }

    data1 = {"JSON": json.dumps(form_dict)}
    _ = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data1
    )

    form_dict['steps'][0]['recipe'] = "A new recipe"
    data2 = {"JSON": json.dumps(form_dict)}
    response = aclient.post(
        url_for("apiv2.metrology_requests_form"),
        data=data2
    )

    assert response.status_code == 200
    assert response.json == {"status": "ok"}
    assert database.session.query(models.MetrologyRequest).count() == ONE_WAFER_ID * ONE_CHIP
    assert database.session.query(models.MetrologyStep).count() == ONE_WAFER_ID * ONE_CHIP * TWO_STEPS
    assert (
        database.session.query(models.MetrologyStep)
        .filter(models.MetrologyStep.station_name == "AFM01")
        .first()
    ).recipe == "A new recipe"
