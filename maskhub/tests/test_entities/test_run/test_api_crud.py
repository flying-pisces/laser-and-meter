import json
import uuid
from flask import url_for
import pytest
import os
from flask import current_app

from maskhub import models
from maskhub.entities.test_request.enums import TestRequestStatus
from tests import TEST_DATA_PATH


@pytest.fixture
def run_data(project):
    return dict(
        name="run123",
        description="this is a run",
        project_id=project.id,
        config=dict(
            tester_id="MEL01",
            sequencer_id="Montana",
        ),
        calibration=dict(
            reversed=1,
            calibrate_z_height=0,
        ),
        expected_measurement_count=6,
        test_software_name="psiqtest",
        test_software_version="v0.0.1",
        test_software_guid=str(uuid.uuid4()),
    )


def test_get(aclient, run_data):
    run = models.Run(**run_data)
    models.db.session.add(run)
    models.db.session.commit()
    response = aclient.get(url_for("apiv2.run", id=run.id))
    assert response.status_code == 200
    assert "id" in response.json
    assert "timestamp" in response.json
    assert response.json["is_spc"] is False
    assert response.json["name"] == run_data["name"]
    assert response.json["description"] == run_data["description"]
    assert response.json["project_id"] == run_data["project_id"]
    assert response.json["config"] == run_data["config"]
    assert response.json["calibration"] == run_data["calibration"]
    assert response.json["expected_measurement_count"] == run_data["expected_measurement_count"]
    assert response.json["test_software_name"] == run_data["test_software_name"]
    assert response.json["test_software_version"] == run_data["test_software_version"]
    assert response.json["test_software_guid"] == run_data["test_software_guid"]


def test_post_without_run_and_tr_runfile(aclient, run_data, testrequest):
    data = run_data.copy()
    data["config"] = json.dumps(data["config"])
    data["calibration"] = json.dumps(data["calibration"])

    data["test_request_id"] = testrequest.id

    response = aclient.post(url_for("apiv2.runs"), data=data)

    assert response.status_code == 200
    assert "id" in response.json
    assert response.json["test_request_id"] == testrequest.id
    assert models.Run.query.get(response.json["id"]).has_runfile is False


def test_post_with_runfile(aclient, run_data):
    data = run_data.copy()
    data["config"] = json.dumps(data["config"])
    data["calibration"] = json.dumps(data["calibration"])
    data["runfile"] = (open(TEST_DATA_PATH / "runfile.xlsx", "rb"), "runfile.xlsx")
    response = aclient.post(url_for("apiv2.runs"), data=data)
    assert response.status_code == 200
    assert "id" in response.json
    assert "timestamp" in response.json
    assert response.json["is_spc"] is False
    assert response.json["name"] == run_data["name"]
    assert response.json["description"] == run_data["description"]
    assert response.json["project_id"] == run_data["project_id"]
    assert response.json["config"] == run_data["config"]
    assert response.json["calibration"] == run_data["calibration"]
    assert response.json["expected_measurement_count"] == run_data["expected_measurement_count"]
    assert response.json["test_software_name"] == run_data["test_software_name"]
    assert response.json["test_software_version"] == run_data["test_software_version"]
    assert response.json["test_software_guid"] == run_data["test_software_guid"]
    assert models.Run.query.get(response.json["id"]).has_runfile is True


def test_post_run_wo_runfile_inherits_tr_runfile(aclient, run_data, testrequest):
    data = run_data.copy()
    data["config"] = json.dumps(data["config"])
    data["calibration"] = json.dumps(data["calibration"])

    data["test_request_id"] = testrequest.id
    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfile.xlsx")
    aclient.post(
        f"/testrequests/{testrequest.id}/runfile",
        data={"runfile": (runfile_filename, "runfile")},
    )
    response = aclient.post(url_for("apiv2.runs"), data=data)

    assert response.status_code == 200
    assert "id" in response.json
    assert response.json["test_request_id"] == testrequest.id
    assert models.Run.query.get(response.json["id"]).has_runfile is True


def test_runfile_upload_under_separate_endpoint(aclient, run):
    """Test a run file upload"""
    post_data = dict(runfile=(open(TEST_DATA_PATH / "runfile.xlsx", "rb"), "runfile.xlsx"))
    upload = aclient.post(url_for("apiv2.run_runfile", id=run.id), data=post_data)
    assert upload.status_code == 200


def test_run_upload_with_mask_id(aclient, mask_empty):
    assert models.Run.query.count() == 0
    response = aclient.post(url_for("apiv2.runs"), data={"mask_id": mask_empty.id, "name": "dummy_run"})
    assert response.status_code == 200
    assert models.Run.query.count() == 1
    assert models.Run.query.one().project_id == mask_empty.project_id


def test_run_upload_with_mask_id_and_project_id_uses_project_id(aclient, user, project, mask_empty):
    other_project = models.Project(name="dummy_project", owner_id=user.id)
    models.db.session.add(other_project)
    models.db.session.commit()

    mask_empty.project_id = other_project.id
    models.db.session.add(mask_empty)
    models.db.session.commit()
    models.db.session.refresh(mask_empty)

    assert models.Run.query.count() == 0
    response = aclient.post(url_for("apiv2.runs"), data={"project_id": project.id, "mask_id": mask_empty.id, "name": "dummy_run"})
    assert response.status_code == 200
    assert models.Run.query.count() == 1
    assert models.Run.query.one().project_id == project.id


@pytest.mark.parametrize(
    "run_data, status_code, subset_error_message",
    [
        pytest.param({"name": "dummy_run"}, 400, "You must provide one of", id="mask_id_and_project_id_not_provided"),
        pytest.param({"name": "dummy_run", "mask_id": 31}, 404, "Could not find mask", id="mask_id_not_found_in_db"),
    ],
)
def test_unsuccessful_run_posts(aclient, run_data, status_code, subset_error_message):
    response = aclient.post(url_for("apiv2.runs"), data=run_data)
    assert response.status_code == status_code
    assert subset_error_message in response.text


def test_test_request_run_linkage(aclient, project, testrequest):
    assert models.Run.query.count() == 0
    testrequest.status = TestRequestStatus.test_definition_inbox.name
    models.db.session.add(testrequest)
    models.db.session.commit()

    data = {"project_id": project.id, "name": "dummy", "test_request_id": testrequest.id}
    response = aclient.post(url_for("apiv2.runs"), data=data)

    assert response.status_code == 200
    assert models.Run.query.count() == 1
    assert models.Run.query.get(response.json["id"]).test_request_id == testrequest.id
    models.db.session.refresh(testrequest)
    assert testrequest.status == TestRequestStatus.testing_in_progress.name


def test_subassembly_test_request_run_linkage(aclient, project, subassembly_test_request):
    assert models.Run.query.count() == 0
    data = {"project_id": project.id, "name": "dummy", "subassembly_test_request_id": subassembly_test_request.id}
    response = aclient.post(url_for("apiv2.runs"), data=data)

    assert response.status_code == 200
    assert models.Run.query.count() == 1
    assert models.Run.query.get(response.json["id"]).subassembly_test_request_id == subassembly_test_request.id


@pytest.mark.parametrize(
    "expected_material_counts",
    [
        pytest.param("a", id="not_a_list"),
        pytest.param("[a]", id="not_a_list_of_lists"),
        pytest.param("[['A']]", id="sublist_does_not_contain_four_elements"),
        pytest.param("[[1, 'A', 2, 3]]", id="first_sublist_element_has_inadequate_type"),
        pytest.param("[['A', 'A', 2, 3]]", id="second_sublist_element_has_inadequate_type"),
        pytest.param("[['A', 0, 'A', 3]]", id="third_sublist_element_has_inadequate_type"),
        pytest.param("[['A', 0, 2, 'A']]", id="fourth_sublist_element_has_inadequate_type"),
        pytest.param("['wafer', 1, 2, 0], ['wafer', 1, 2, 0]", id="duplicate_entry"),
    ],
)
def test_invalid_expected_material_counts_post(aclient, project, expected_material_counts):
    response = aclient.post(
        url_for("apiv2.runs"), data={"project_id": project.id, "name": "dummy", "expected_material_counts": expected_material_counts}
    )
    assert response.status_code == 400
    assert "Error decoding expected_material_counts" in response.text


@pytest.mark.parametrize(
    "expected_material_counts",
    [
        pytest.param("[['wafer', 0, 1, 2]]", id="single_list"),
        pytest.param("[['wafer', 0, 2, 3], ['wafer2', 0, 2, 4]]", id="multiple_list"),
        pytest.param("", id="empty_input"),
    ],
)
def test_valid_expected_material_counts_post(aclient, project, expected_material_counts):
    response = aclient.post(
        url_for("apiv2.runs"), data={"project_id": project.id, "name": "dummy", "expected_material_counts": expected_material_counts}
    )
    assert response.status_code == 200
    assert response.json["id"] == 1
