import pytest
from datetime import datetime, timedelta, timezone
from io import BytesIO

from maskhub import models
from maskhub.models import TestRequest, TestStation
from werkzeug.datastructures import ImmutableMultiDict
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.sub_forms import TestTimeForm
from maskhub.entities.test_request.run_file import get_complete_runfile
from maskhub.entities.test_request.frontend import is_duration_mismatched
from maskhub.entities.standard_test.runfile import get_test_runfile_duration
from tests import TEST_DATA_PATH


example_runfile = TEST_DATA_PATH.joinpath("runfile.xlsx")


def test_shows_new_test_request_form(aclient, mask_with_wafer):
    response = aclient.get(f"/testrequests/new?test_type=Wafer&mask_id={mask_with_wafer.id}&submit=Next")

    assert response.status_code == 200
    assert b"Wafer Test Request" in response.data


def test_shows_copy_test_request_form(aclient, wafer_test_request, wafer_form_data):
    response = aclient.get(f"/testrequests/{wafer_test_request.id}/copy")

    assert response.status_code == 200
    assert b"Wafer Test Request" in response.data


def test_creates_test_request(wafer_form_data, aclient, ignored_csrf, user, mask_with_wafer, database, mocker):
    mock_on_create = mocker.patch("maskhub.entities.test_request.notify.on_submit")

    response = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    assert response.status_code == 302
    test_request = TestRequest.query.one()
    assert test_request.requestor_id == user.id
    assert test_request.mask.id == mask_with_wafer.id
    assert test_request.status == TestRequestStatus.test_definition_inbox.name
    assert test_request.test_goal == "Screening - System Build"
    assert not database.session.new
    mock_on_create.assert_called_once_with(test_request)


def test_shows_errors_for_bad_test_request(wafer_form_data, aclient, ignored_csrf):
    wafer_form_data["material_details"]["validation_lot_id"] = ""

    _ = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )
    assert TestRequest.query.count() == 0


def test_updates_test_request(wafer_form_data, aclient, ignored_csrf, mask_with_wafer):
    now = datetime.now(timezone.utc)
    created_date = now - timedelta(days=30)
    original = TestRequest(
        updated=created_date,
        created=created_date,
        meta={
            "form_data": "old",
        },
        mask_id=mask_with_wafer.id,
    )
    models.db.session.add(original)
    models.db.session.commit()

    response = aclient.post(
        f"/testrequests/{original.id}/edit",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    assert response.status_code == 302
    after = TestRequest.query.one()
    assert after.id == original.id
    assert after.created == created_date.replace(tzinfo=None)
    assert after.updated >= now.replace(tzinfo=None)
    assert not models.db.session.dirty


def test_displays_test_request(wafer_form_data, aclient, database):
    original = TestRequest(
        meta={
            "form_data": wafer_form_data,
        }
    )
    database.session.add(original)
    database.session.commit()

    response = aclient.get(f"/testrequests/{original.id}")

    assert response.status_code == 200
    html = response.data.decode("utf-8")
    assert f"{wafer_form_data['overview']['department']}" in html


def test_displays_test_request_without_wafer(form_data_without_wafer, aclient, database):
    original = TestRequest(
        meta={
            "form_data": form_data_without_wafer,
        }
    )
    database.session.add(original)
    database.session.commit()

    response = aclient.get(f"/testrequests/{original.id}")

    assert response.status_code == 200
    html = response.data.decode("utf-8")
    assert f"{form_data_without_wafer['overview']['department']}" in html


def test_displays_request_without_complete_data(aclient, database):
    original = TestRequest(meta={})
    database.session.add(original)
    database.session.commit()

    response = aclient.get(f"/testrequests/{original.id}")

    assert response.status_code == 200


def test_shows_edit_form(wafer_form_data, aclient, database):
    original = TestRequest(
        meta={
            "form_data": wafer_form_data,
        }
    )
    database.session.add(original)
    database.session.commit()

    response = aclient.get(f"/testrequests/{original.id}/edit")

    assert response.status_code == 200
    html = response.data.decode("utf-8")
    assert wafer_form_data["overview"]["priority"] in html


def test_shows_empty_edit_form_without_complete_data(aclient, database):
    original = TestRequest()
    database.session.add(original)
    database.session.commit()

    response = aclient.get(f"/testrequests/{original.id}/edit")

    assert response.status_code == 200
    html = response.data.decode("utf-8")
    assert f'<a href="/testrequests/{original.id}">Go Back</a>' in html


def test_shows_errors_for_bad_test_request_update(wafer_form_data, aclient, ignored_csrf, database):
    original = TestRequest(
        meta={
            "form_data": {"test_type": "Wafer"},
        }
    )
    database.session.add(original)
    database.session.commit()
    wafer_form_data["material_details"]["validation_lot_id"] = ""
    aclient.post(
        f"/testrequests/{original.id}/edit",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    after = TestRequest.query.one()
    assert after.meta["form_data"] == {"test_type": "Wafer"}


def test_sets_test_approval(aclient, user, mask_with_wafer, database, mocker):
    mock_on_status_change = mocker.patch("maskhub.entities.test_request.notify.on_status_change")

    now = datetime.now(timezone.utc)
    created_date = now - timedelta(days=30)

    original = TestRequest(
        updated=created_date,
        status=TestRequestStatus.test_definition_inbox.name,
        has_runfile=True,
        test_time=10,
        is_npi=True,
        meta={"form_data": {"test_type": "Wafer"}},
    )
    database.session.add(original)

    station_one = TestStation(name="one")
    station_two = TestStation(name="two")
    station_three = TestStation(name="three")

    expected_stations = [
        station_one,
        station_three,
    ]
    database.session.add(station_one)
    database.session.add(station_two)
    database.session.add(station_three)
    database.session.commit()

    expected_test_time = 8

    response = aclient.post(
        f"/testrequests/{original.id}/test_approval",
        data={"compatible_stations": [s.id for s in expected_stations], "test_time": expected_test_time},
    )

    assert response.status_code == 302
    test_request = TestRequest.query.get(original.id)
    assert test_request.compatible_stations == expected_stations
    assert test_request.test_contact == user
    assert test_request.updated >= now.replace(tzinfo=None)
    assert test_request.test_time == expected_test_time
    assert not database.session.dirty
    mock_on_status_change.assert_called_once_with(test_request, user)


@pytest.mark.parametrize(
    "form_data",
    [
        pytest.param(
            {"test_time": None, "compatible_stations": [1], "has_runfile": True},
            id="missing_estimated_test_time",
        ),
        pytest.param(
            {"test_time": 8, "compatible_stations": [], "has_runfile": True},
            id="missing_compatible_stations",
        ),
        pytest.param(
            {"test_time": 8, "compatible_stations": [1], "has_runfile": False},
            id="missing_runfile",
        ),
    ],
)
def test_sets_test_approval_errors_if_fields_not_filled(aclient, mocker, user, database, teststation, form_data):
    now = datetime.now(timezone.utc)
    created_date = now - timedelta(days=30)

    original = TestRequest(
        updated=created_date,
        status=TestRequestStatus.test_definition_inbox.name,
        has_runfile=form_data["has_runfile"],
        is_npi=False,
        meta={"form_data": {"test_type": "Wafer"}},
    )

    database.session.add(original)
    database.session.commit()
    response = aclient.post(
        f"/testrequests/{original.id}/test_approval",
        data=form_data,
    )
    assert response.status_code == 302
    assert not original.compatible_stations
    assert not original.test_time


def test_uploads_runfile(aclient, user, mask_with_wafer, database, mocker):
    data = b"This is a Runfile someone from T&M uploaded"
    mock_store = mocker.patch(
        "maskhub.entities.test_request.frontend.store_request_runfile",
        return_value=BytesIO(data),
    )

    original = TestRequest()
    database.session.add(original)
    database.session.commit()

    response = aclient.post(
        f"/testrequests/{original.id}/runfile",
        data={
            "runfile": example_runfile.open("rb"),
        },
    )

    assert response.status_code == 302
    assert original.has_runfile is True
    mock_store.assert_called_once()

    database.session.refresh(original)
    assert original.test_time is not None


def test_downloads_runfile(aclient, wafer_form_data, mask_with_wafer, database, mocker):
    data = b"This is a Runfile someone from T&M uploaded"
    get_runfile = mocker.patch(
        "maskhub.entities.test_request.frontend.get_complete_runfile",
        return_value=BytesIO(data),
    )

    test_request = TestRequest(
        mask_id=mask_with_wafer.id,
        meta={
            "form_data": wafer_form_data,
        },
    )
    database.session.add(test_request)
    database.session.commit()

    lot_id = wafer_form_data["material_details"]["lot_id"]
    expected_filename = f"Runfile_TestRequest{test_request.id}_{mask_with_wafer.testsite.name}_{lot_id}_Wafer.xlsx"

    response = aclient.get(f"/testrequests/{test_request.id}/runfile")

    assert response.status_code == 200
    assert response.data == data
    assert response.headers["Content-Disposition"] == f"attachment; filename={expected_filename}"
    get_runfile.assert_called_once_with(test_request)


def test_updates_status(aclient, user, wafer_form_data, database, mocker):
    mock_on_status_change = mocker.patch("maskhub.entities.test_request.notify.on_status_change")
    new_status = TestRequestStatus.archived.name
    now = datetime.now(timezone.utc)
    created_date = now - timedelta(days=30)
    original = TestRequest(
        updated=created_date,
        meta={
            "form_data": wafer_form_data,
        },
        status=TestRequestStatus.completed.name,
    )
    database.session.add(original)
    database.session.commit()

    response = aclient.post(
        f"/testrequests/{original.id}/status",
        data={
            "status": new_status,
        },
    )

    assert response.status_code == 302 or 200

    test_request = TestRequest.query.get(original.id)
    assert test_request.status == new_status
    assert test_request.updated >= now.replace(tzinfo=None)
    assert not database.session.dirty
    mock_on_status_change.assert_called_once_with(test_request, user)


def test_does_not_update_to_invalid_status(aclient, wafer_form_data, database):
    now = datetime.now(timezone.utc)
    created_date = now - timedelta(days=30)
    original_status = TestRequestStatus.completed.name
    original = TestRequest(
        updated=created_date,
        meta={
            "form_data": wafer_form_data,
        },
        status=original_status,
    )
    database.session.add(original)
    database.session.commit()

    response = aclient.post(
        f"/testrequests/{original.id}/status",
        data={
            "status": "some_other_status",
        },
    )

    assert response.status_code == 400

    test_request = TestRequest.query.get(original.id)
    assert test_request.status == original_status
    assert test_request.updated == created_date.replace(tzinfo=None)


def test_sets_test_instructions(aclient, database, wafer_test_request):
    test_instructions = "SomeRandomT&MInstructions"

    assert not wafer_test_request.test_instructions

    response = aclient.post(
        f"/testrequests/{wafer_test_request.id}/test_instructions",
        data={
            "test_instructions": test_instructions,
        },
    )

    assert response.status_code == 302

    test_request = TestRequest.query.get(wafer_test_request.id)
    assert test_request.test_instructions == test_instructions
    assert not database.session.dirty


def test_sets_operations_approval(aclient, database, user, mocker):
    mock_on_status_change = mocker.patch("maskhub.entities.test_request.notify.on_status_change")
    start = datetime.now(timezone.utc)
    created = start - timedelta(days=30)
    original = TestRequest(
        updated=created,
        status=TestRequestStatus.operations_inbox.name,
    )
    database.session.add(original)
    database.session.commit()

    response = aclient.post(f"/testrequests/{original.id}/operations_approval")

    assert response.status_code == 302

    test_request = TestRequest.query.get(original.id)
    assert test_request.operations_contact == user
    assert test_request.status == TestRequestStatus.test_queue.name
    assert test_request.updated >= start.replace(tzinfo=None)
    assert not database.session.dirty
    mock_on_status_change.assert_called_once_with(test_request, user)


def _flatten_form_data(d, parent_key="", sep="."):
    items = []
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(_flatten_form_data(v, new_key, sep=sep).items())
        else:
            items.append((new_key, v))
    form_data = dict(items)
    form_data["flattened"] = True
    return form_data


def test_manual_test_time_edit(wafer_test_request, aclient):
    form = TestTimeForm(hours=10, minutes=10, seconds=10)
    response = aclient.post(f"/testrequests/{wafer_test_request.id}/set_run_duration", data=form.data)

    assert response.status_code == 302
    assert wafer_test_request.test_time == round(form.hours.data + form.minutes.data / 60 + form.seconds.data / 3600, 2)


def test_automated_test_time_edit(wafer_test_request, aclient):
    response = aclient.post(f"/testrequests/{wafer_test_request.id}/runfile", data={"runfile": example_runfile.open("rb")})
    assert wafer_test_request.has_runfile

    response = aclient.post(f"/testrequests/{wafer_test_request.id}/estimate_run_duration")

    assert response.status_code == 302
    runfile = get_complete_runfile(wafer_test_request)
    assert wafer_test_request.test_time == round(get_test_runfile_duration(runfile, die_level=False) / 3600, 2)


def test_shows_warning_on_test_time_mismatch(aclient, database, wafer_test_request, runfile):
    response = aclient.post(f"/testrequests/{wafer_test_request.id}/runfile", data={"runfile": example_runfile.open("rb")})
    assert response.status_code == 302
    assert wafer_test_request.has_runfile

    wafer_test_request.standard_tests = [runfile.standardtest]
    database.session.add(wafer_test_request)
    database.session.commit()
    assert len(wafer_test_request.standard_tests) == 1

    wafer_test_request.test_time += 15
    assert is_duration_mismatched(wafer_test_request)

    response = aclient.get(f"/testrequests/{wafer_test_request.id}")
    assert response.status_code == 200
    html = response.data.decode("utf-8")
    assert "Estimated Total Test Time:" in html
