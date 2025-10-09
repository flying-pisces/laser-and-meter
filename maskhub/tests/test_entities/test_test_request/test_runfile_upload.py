from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from botocore.exceptions import ClientError
from flask import session
from openpyxl.reader.excel import load_workbook

from maskhub.models import TestRequest, Run
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.run_file import (
    get_complete_runfile,
    set_test_request,
    BadRunMappingError,
)
from . import get_data_from_region
from tests import TEST_DATA_PATH


runfile = TEST_DATA_PATH.joinpath("runfile.xlsx")
runfile_with_test_request = TEST_DATA_PATH.joinpath("runfile_with_test_request.xlsx")


@pytest.fixture
def mock_get_runfile(mocker):
    return mocker.patch("maskhub.entities.test_request.run_file.get_request_runfile")


def test_returns_run_file_with_test_request_id(database, mock_get_runfile, mocker):
    stream = runfile.open("rb")
    mocker.patch.object(stream, "seek").side_effect = RuntimeError(
        "S3 Data Streams Cannot Seek"
    )

    mock_get_runfile.return_value = stream

    last_row_in_test_sheet = 21
    test_request = TestRequest()
    database.session.add(test_request)
    database.session.commit()

    returned_data = get_complete_runfile(test_request)
    material_sheet = load_workbook(returned_data)["Material"]

    assert material_sheet[last_row_in_test_sheet][0].value == "notify"
    assert material_sheet[last_row_in_test_sheet][1].value == "UNWJGD7SS"

    link_row = material_sheet[last_row_in_test_sheet + 1]
    assert link_row[0].value == "Test Request ID"
    assert link_row[1].value == test_request.id


def test_handles_run_file_with_existing_test_request_id(database, mock_get_runfile):
    mock_get_runfile.return_value = runfile_with_test_request.open("rb")

    test_request = TestRequest()
    database.session.add(test_request)
    database.session.commit()

    returned_data = get_complete_runfile(test_request)
    material_sheet = load_workbook(returned_data)["Material"]

    link_row = material_sheet[14]
    assert link_row[0].value == "Test Request ID"
    assert link_row[1].value == test_request.id


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(FileNotFoundError("no runfile"), id="local"),
        pytest.param(ClientError({"message": "no runfile"}, "s3.get"), id="s3"),
    ],
)
def test_handles_missing_run_file(
    mock_get_runfile, wafer_test_request, testsite_with_wafer, wafer_form_data, error
):
    mock_get_runfile.side_effect = error
    expected_data = [
        ["Run ID", wafer_test_request.name.replace(" ", "_"), None],
        ["Test Request ID", wafer_test_request.id, None],
        ["mask_id", wafer_test_request.mask_id, None],
    ]

    returned_data = get_complete_runfile(wafer_test_request)
    material_sheet = load_workbook(returned_data)["Material"]

    assert get_data_from_region(material_sheet, expected_data, 2, 1) == expected_data
    mock_get_runfile.assert_called_once_with(wafer_test_request)


def test_sets_test_request_on_run(database, mocker, user):
    mock_on_status_change = mocker.patch(
        "maskhub.entities.test_request.notify.on_status_change"
    )
    session["user"] = {"preferred_username": user.username}

    expected_id = 567
    now = datetime.now(tz=timezone.utc)
    created_date = now - timedelta(days=30)
    test_request = TestRequest(
        id=expected_id,
        updated=created_date,
        status=TestRequestStatus.test_queue.name,
    )
    database.session.add(test_request)

    run = Run(project_id=1, name="some run")
    database.session.add(run)
    database.session.commit()

    set_test_request(run, runfile_with_test_request.open("rb"))

    assert run.test_request == test_request
    assert test_request.status == TestRequestStatus.testing_in_progress.name
    assert test_request.updated.replace(tzinfo=timezone.utc) >= now
    mock_on_status_change.assert_called_once_with(test_request, user)


def test_handles_run_without_test_request(database):
    run = Run(project_id=1, name="some run")
    database.session.add(run)

    set_test_request(run, runfile.open("rb"))

    assert run.test_request is None
    assert run.test_request_id is None


def test_handles_run_with_bad_test_request(database):
    run = Run(project_id=1, name="some run")
    database.session.add(run)

    set_test_request(run, runfile_with_test_request.open("rb"))

    assert run.test_request is None
    assert run.test_request_id is None


def test_handles_run_with_bad_run_file(database):
    run = Run(project_id=1, name="some run")
    database.session.add(run)

    with pytest.raises(BadRunMappingError):
        set_test_request(run, BytesIO(b"Not valid Excel"))

    assert run.test_request is None
