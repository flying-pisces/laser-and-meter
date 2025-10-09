import os
from werkzeug.datastructures import ImmutableMultiDict
from flask import current_app, url_for
import pytest

from maskhub import models
from maskhub.models import TestRequest
from tests.test_entities.test_test_request.test_frontend import _flatten_form_data
from maskhub.entities.test_request.enums import TestRequestStatus


@pytest.fixture(autouse=True)
def mock_trigger_runfile_generation_job(mocker):
    return mocker.patch("maskhub.entities.test_request.frontend.trigger_runfile_generation_job")


@pytest.fixture
def standard_test_runfile(aclient, standard_test):
    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfile.xlsx")
    aclient.post(
        url_for("apiv2.standardtest_runfiles", id=standard_test.id),
        data={"runfile": (runfile_filename, "runfile")},
    )
    standard_test_runfile = models.StandardTestRunFile.query.get(standard_test.runfile[0].id)
    standard_test_runfile.is_por = True
    standard_test_runfile.test_duration = 10
    models.db.session.add(standard_test_runfile)
    models.db.session.commit()

    return standard_test.runfile[0]


def test_por_succcessful_move_edit(
    aclient, wafer_form_data, standard_test, standard_test_runfile, ignored_csrf, mock_trigger_runfile_generation_job
):
    del wafer_form_data["test_details"]["standard_device_list"]

    assert TestRequest.query.count() == 0

    _ = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    assert TestRequest.query.count() == 1

    test_request = TestRequest.query.one_or_none()

    assert test_request.is_npi
    assert test_request.status == TestRequestStatus.test_definition_inbox.name

    wafer_form_data["test_details"]["standard_device_list"] = standard_test.name + " (#" + str(standard_test.id)
    _ = aclient.post(
        f"/testrequests/{test_request.id}/edit",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    mock_trigger_runfile_generation_job.assert_called_once()

    assert test_request.status == TestRequestStatus.pre_queue.name


def test_por_succcessful_move_edit_no_runfile_generation(
    aclient, wafer_form_data, standard_test, standard_test_runfile, ignored_csrf, mock_trigger_runfile_generation_job
):
    del wafer_form_data["test_details"]["standard_device_list"]

    assert TestRequest.query.count() == 0

    _ = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    assert TestRequest.query.count() == 1

    test_request = TestRequest.query.one_or_none()

    assert test_request.is_npi
    assert test_request.status == TestRequestStatus.test_definition_inbox.name

    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfile.xlsx")
    aclient.post(
        f"/testrequests/{test_request.id}/runfile",
        data={"runfile": (runfile_filename, "runfile")},
    )

    wafer_form_data["test_details"]["standard_device_list"] = standard_test.name + " (#" + str(standard_test.id)
    _ = aclient.post(
        f"/testrequests/{test_request.id}/edit",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    mock_trigger_runfile_generation_job.assert_not_called()

    assert test_request.status == TestRequestStatus.pre_queue.name


def test_por_unsuccessful_move_new(aclient, wafer_form_data, ignored_csrf):
    assert TestRequest.query.count() == 0

    _ = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    assert TestRequest.query.count() == 1

    test_request = TestRequest.query.one_or_none()

    assert test_request.status == TestRequestStatus.test_definition_inbox.name


def test_por_unsucccessful_move_edit(aclient, wafer_form_data, standard_test, standard_test_runfile, ignored_csrf):
    del wafer_form_data["test_details"]["standard_device_list"]

    assert TestRequest.query.count() == 0

    _ = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    assert TestRequest.query.count() == 1

    test_request = TestRequest.query.one_or_none()

    assert test_request.is_npi
    assert test_request.status == TestRequestStatus.test_definition_inbox.name

    _ = aclient.post(
        f"/testrequests/{test_request.id}/edit",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    assert test_request.status == TestRequestStatus.test_definition_inbox.name
