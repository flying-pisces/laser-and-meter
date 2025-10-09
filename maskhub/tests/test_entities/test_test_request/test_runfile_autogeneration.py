import io
import pandas as pd
import pytest
from flask import url_for
from maskhub import models
from maskhub.entities.test_request.frontend import (
    generate_request_runfile,
    _get_runfile_generation_message,
)
from maskhub.testrunfile_autogen.generator import IGNORED_SHEETS_FOR_POR_STANDARD_TESTS, INHERITED_MATERIAL_SHEET_HEADERS
from maskhub.storage import get_runfile_file
from tests import TEST_DATA_PATH


@pytest.fixture()
def standard_test_with_runfile(aclient, standard_test):
    aclient.post(url_for("apiv2.standardtest_generate_runfile", id=standard_test.id))
    runfile = models.StandardTestRunFile.query.join(models.StandardTest).filter(models.StandardTest.id == standard_test.id).one()
    models.db.session.add(runfile)
    models.db.session.commit()
    yield standard_test


@pytest.fixture()
def standard_test_with_por_runfile(standard_test_with_runfile):
    standard_test_runfile = standard_test_with_runfile.runfile[0]
    standard_test_runfile.is_por = True
    models.db.session.add(standard_test_runfile)
    models.db.session.commit()
    yield standard_test_with_runfile


@pytest.fixture()
def standard_test_with_por_runfile_multiple_tabs(aclient, standard_test):
    aclient.post(
        url_for("apiv2.standardtest_runfiles", id=standard_test.id),
        data={"runfile": (TEST_DATA_PATH / "runfile.xlsx").open("rb")},
    )
    models.db.session.refresh(standard_test)
    standard_test_runfile_with_multiple_tabs = standard_test.runfile[0]
    standard_test_runfile_with_multiple_tabs.is_por = True
    models.db.session.add(standard_test_runfile_with_multiple_tabs)
    models.db.session.commit()
    yield standard_test


@pytest.fixture()
def standard_test_with_por_runfile_with_mask_device_information(aclient, standard_test):
    aclient.post(
        url_for("apiv2.standardtest_runfiles", id=standard_test.id),
        data={"runfile": (TEST_DATA_PATH / "runfiles" / "runfile_mask_device_info_attached.xlsx").open("rb")},
    )
    models.db.session.refresh(standard_test)
    standard_test_runfile_with_multiple_tabs = standard_test.runfile[0]
    standard_test_runfile_with_multiple_tabs.is_por = True
    models.db.session.add(standard_test_runfile_with_multiple_tabs)
    models.db.session.commit()
    yield standard_test


def test_runfile_autogeneration_no_standard_test(aclient, mask_with_manifest_test_request):
    generate_request_runfile(mask_with_manifest_test_request.id)
    response = aclient.get(
        url_for(
            "frontend.download_runfile",
            testrequest_id=mask_with_manifest_test_request.id,
        )
    )
    assert response.status_code == 200
    message, flag = _get_runfile_generation_message(mask_with_manifest_test_request.id)
    assert "No standard test" in message
    assert flag
    assert mask_with_manifest_test_request.has_runfile is True
    testrequest = models.TestRequest.query.get(mask_with_manifest_test_request.id)
    assert testrequest.test_time is not None


def test_runfile_autogeneration_integration_with_standard_test(aclient, mask_with_manifest_test_request, standard_test_with_por_runfile):
    test_request = _associate_standard_to_test_request(standard_test_with_por_runfile, mask_with_manifest_test_request)
    generate_request_runfile(test_request.id)
    response = aclient.get(url_for("frontend.download_runfile", testrequest_id=test_request.id))
    assert response.status_code == 200
    standard_test_runfile = standard_test_with_por_runfile.runfile[0]
    runfile_contents = get_runfile_file(standard_test_with_por_runfile, standard_test_runfile)

    test_request_runfile_device_list_df = _get_sheet_name_dataframe(response.data, "Device List")
    test_request_runfile_default_test_settings_df = _get_sheet_name_dataframe(response.data, "Default_Test_Settings")
    standard_test_runfile_device_list_df = pd.read_excel(runfile_contents, "Device List")
    standard_test_runfile_default_test_settings_df = pd.read_excel(runfile_contents, "Default_Test_Settings")

    pd.testing.assert_frame_equal(test_request_runfile_device_list_df, standard_test_runfile_device_list_df)
    pd.testing.assert_frame_equal(
        test_request_runfile_default_test_settings_df,
        standard_test_runfile_default_test_settings_df,
    )
    assert test_request.has_runfile is True


def test_runfile_autogeneration_inherits_other_sheets_from_standard_test(
    aclient,
    mask_with_manifest_test_request,
    standard_test_with_por_runfile_multiple_tabs,
):
    test_request = _associate_standard_to_test_request(standard_test_with_por_runfile_multiple_tabs, mask_with_manifest_test_request)
    generate_request_runfile(test_request.id)
    response = aclient.get(url_for("frontend.download_runfile", testrequest_id=test_request.id))
    assert response.status_code == 200
    standard_test_runfile = standard_test_with_por_runfile_multiple_tabs.runfile[0]
    runfile_contents = get_runfile_file(standard_test_with_por_runfile_multiple_tabs, standard_test_runfile)

    por_runfile_multiple_tabs = pd.ExcelFile(runfile_contents)
    for sn in por_runfile_multiple_tabs.sheet_names:
        if sn not in IGNORED_SHEETS_FOR_POR_STANDARD_TESTS:
            pd.testing.assert_frame_equal(
                por_runfile_multiple_tabs.parse(sn),
                _get_sheet_name_dataframe(response.data, sn),
            )
        else:
            with pytest.raises(AssertionError):
                pd.testing.assert_frame_equal(
                    por_runfile_multiple_tabs.parse(sn),
                    _get_sheet_name_dataframe(response.data, sn),
                )
    assert test_request.has_runfile is True


def test_runfile_autogeneration_inherits_material_sheet_device_information(
    aclient,
    mask_with_manifest_test_request,
    standard_test_with_por_runfile_with_mask_device_information,
):
    test_request = _associate_standard_to_test_request(
        standard_test_with_por_runfile_with_mask_device_information, mask_with_manifest_test_request
    )
    generate_request_runfile(test_request.id)
    response = aclient.get(url_for("frontend.download_runfile", testrequest_id=test_request.id))
    assert response.status_code == 200
    standard_test_runfile = standard_test_with_por_runfile_with_mask_device_information.runfile[0]
    runfile_contents = get_runfile_file(standard_test_with_por_runfile_with_mask_device_information, standard_test_runfile)

    por_runfile_with_mask_information = pd.ExcelFile(runfile_contents)
    por_runfile_material_df = por_runfile_with_mask_information.parse("Material")
    key_column = por_runfile_material_df.columns[0]
    value_column = por_runfile_material_df.columns[1]
    generated_runfile_material_df = _get_sheet_name_dataframe(response.data, "Material")
    for header in INHERITED_MATERIAL_SHEET_HEADERS:
        assert (
            por_runfile_material_df.loc[por_runfile_material_df[key_column] == header, value_column].values[0]
            == generated_runfile_material_df.loc[generated_runfile_material_df[key_column] == header, value_column].values[0]  # noqa
        )
    assert test_request.has_runfile is True


def test_warning_for_standard_test_runfile_not_por(mask_with_manifest_test_request, standard_test_with_runfile):
    test_request = _associate_standard_to_test_request(standard_test_with_runfile, mask_with_manifest_test_request)
    message, flag = _get_runfile_generation_message(test_request.id)
    assert "No POR runfile" in message
    assert flag


def test_warning_for_standard_test_no_runfile(mask_with_manifest_test_request, standard_test):
    test_request = _associate_standard_to_test_request(standard_test, mask_with_manifest_test_request)
    message, flag = _get_runfile_generation_message(test_request.id)
    assert "No runfile found" in message
    assert flag is False


def _get_sheet_name_dataframe(data: io.BytesIO, sheet_name: str) -> pd.DataFrame:
    return pd.read_excel(data, sheet_name)


def _associate_standard_to_test_request(standard_test: models.StandardTest, test_request: models.TestRequest) -> models.TestRequest:
    standard_test = models.StandardTest.query.one()
    test_request.standard_tests = [standard_test]
    models.db.session.add(test_request)
    models.db.session.commit()
    return test_request
