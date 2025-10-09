import os

from flask import current_app


def test_bad_runfile_on_die_test(aclient, die_testrequest):
    assert die_testrequest.bad_runfile is False

    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfiles/run_13326.xlsx")
    aclient.post(
        f"/testrequests/{die_testrequest.id}/runfile",
        data={"runfile": (runfile_filename, "runfile")},
    )

    assert die_testrequest.bad_runfile is False


def test_bad_runfile_on_custom_wafer_test(aclient, wafer_test_request):
    assert wafer_test_request.bad_runfile is False

    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfiles/run_13326.xlsx")
    aclient.post(
        f"/testrequests/{wafer_test_request.id}/runfile",
        data={"runfile": (runfile_filename, "runfile")},
    )

    assert wafer_test_request.bad_runfile is False


def test_bad_runfile_on_optical_wafer_test(aclient, wafer_optical_test_request):
    assert wafer_optical_test_request.bad_runfile is False

    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfiles/TR3072.xlsx")
    aclient.post(
        f"/testrequests/{wafer_optical_test_request.id}/runfile",
        data={"runfile": (runfile_filename, "runfile")},
    )

    assert wafer_optical_test_request.bad_runfile is True


def test_bad_runfile_on_electrical_wafer_test(aclient, wafer_electrical_test_request):
    assert wafer_electrical_test_request.bad_runfile is False

    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfiles/TR3072.xlsx")
    aclient.post(
        f"/testrequests/{wafer_electrical_test_request.id}/runfile",
        data={"runfile": (runfile_filename, "runfile")},
    )

    assert wafer_electrical_test_request.bad_runfile is True
