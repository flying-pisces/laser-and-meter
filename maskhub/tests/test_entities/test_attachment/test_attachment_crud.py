import json
import pytest
from flask import url_for
from maskhub import models
from maskhub.entities.attachment import parse
from maskhub.entities.attachment.crud import MAX_FILE_UPLOADS


@pytest.fixture()
def attachment_data(project, sample_tiff):
    return {
        "target_model_name": "project",
        "target_model_id": project.id,
        "name": "name",
        "meta": "{}",
        "files": [(sample_tiff, "sample.tiff")],
    }


@pytest.mark.parametrize(
    "update_key, update_value",
    [
        pytest.param("target_model_name", "PROJECT", id="target_model_name_invariant_to_caps"),
        pytest.param(
            "target_model_name", "Project", id="target_model_name_invariant_to_upper_case"
        ),
    ],
)
def test_attachments_post_image(aclient, mocker, update_key, update_value, attachment_data, sample_tiff):
    attachment_data[update_key] = update_value
    sample_tiff_copy = sample_tiff.read()
    sample_tiff.seek(0)
    assert models.Attachment.query.count() == 0
    response = aclient.post(url_for("apiv2.attachments"), data=attachment_data)
    assert response.status_code == 200
    assert models.Attachment.query.count() == 1
    attachment = models.Attachment.query.one()
    assert attachment.extension == ".tiff"
    assert attachment.path
    assert attachment.size
    assert parse.get_attachment_file(attachment.path).read() == sample_tiff_copy
    thumbnail_path = parse.get_attachment_image_thumbnail_filepath(attachment.path)
    assert parse.get_attachment_file(thumbnail_path).read() != sample_tiff_copy


@pytest.mark.parametrize(
    "update_key, update_value, error",
    [
        pytest.param("target_model_name", "invalid", "LookupError", id="invalid_target_model_name"),
        pytest.param(
            "target_model_name", models.Attachment.model_name, "IntegrityError", id="attachment_as_target_model_name"
        ),
        pytest.param("target_model_id", "9999", "LookupError", id="invalid_target_model_id"),
        pytest.param("meta", 'invalid', "JSONDecodeError", id="invalid_meta")
    ],
)
def test_unsuccessful_attachments_post(aclient, attachment_data, project_attachment, update_key, update_value, error):
    attachment_data[update_key] = update_value
    response = aclient.post(url_for("apiv2.attachments"), data=attachment_data)
    assert response.status_code == 400
    assert error in response.text


def test_multiple_attachments_post(aclient, project, sample_tiff, sample_json):
    attachment_data = {
        "target_model_name": "project",
        "target_model_id": project.id,
        "description": "dummy_description",
        "meta": '{"a": 2}',
        "files": [(sample_tiff, "sample.tiff"), (sample_json, "sample.json")]
    }
    assert models.Attachment.query.count() == 0
    response = aclient.post(url_for("apiv2.attachments"), data=attachment_data)
    assert len(response.json) == 2
    assert models.Attachment.query.count() == 2
    attachments = models.Attachment.query.all()
    assert all(a.name == "sample" for a in attachments)
    assert all(a.target_model_name == attachment_data["target_model_name"] for a in attachments)
    assert all(a.target_model_id == attachment_data["target_model_id"] for a in attachments)
    assert all(a.description == attachment_data["description"] for a in attachments)
    assert all(a.meta == json.loads(attachment_data["meta"]) for a in attachments)


def test_unsuccessful_multiple_attachments_post(aclient, project, sample_tiff):
    attachment_data = {
        "target_model_name": "project",
        "target_model_id": project.id,
        "files": [(sample_tiff, "sample.tiff")] * (MAX_FILE_UPLOADS + 1)
    }
    response = aclient.post(url_for("apiv2.attachments"), data=attachment_data)
    assert response.status_code == 400
    assert f"Cannot upload more than {MAX_FILE_UPLOADS}" in response.text


def test_attachments_get(aclient, project_attachment):
    response = aclient.get(
        url_for(
            "apiv2.attachments",
            target_model_name=project_attachment.target_model_name,
            target_model_id=project_attachment.target_model_id
        )
    )
    assert response.status_code == 200
    assert len(response.json) == 1


@pytest.mark.parametrize(
    "update_key, update_value, error",
    [
        pytest.param("target_model_name", "invalid", "LookupError", id="invalid_target_model_name"),
        pytest.param("target_model_id", "9999", "LookupError", id="invalid_target_model_id"),
    ],
)
def test_unsuccessful_attachments_get(aclient, attachment_data, update_key, update_value, error):
    attachment_data[update_key] = update_value
    response = aclient.get(
        url_for(
            "apiv2.attachments",
            target_model_name=attachment_data["target_model_name"],
            target_model_id=attachment_data["target_model_id"],
        )
    )
    assert response.status_code == 400
    assert error in response.text


def test_get_attachments_by_id(aclient, project_attachment):
    response = aclient.get(url_for("apiv2.attachment", id=project_attachment.id))
    assert response.status_code == 200
    assert response.json["id"] == project_attachment.id


def test_get_attachments_file_by_id(aclient, project_attachment, sample_tiff):
    response = aclient.get(url_for("apiv2.attachment_file", id=project_attachment.id))
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "octet-stream"
    assert "attachment; filename=" in response.headers["Content-Disposition"]
    sample_tiff.seek(0)
    expected_content = sample_tiff.read()
    assert response.data == expected_content


def test_delete_attachments_by_id(aclient, project_attachment):
    assert models.Attachment.query.count() == 1
    assert parse.get_attachment_file(project_attachment.path).read()
    aclient.delete(url_for("apiv2.attachment", id=project_attachment.id))
    with pytest.raises(FileNotFoundError):
        parse.get_attachment_file(project_attachment.path).read()
    assert models.Attachment.query.count() == 0


@pytest.mark.parametrize(
    "update_key, update_value",
    [
        pytest.param("name", "newname", id="update_name"),
        pytest.param("name", "", id="no_name"),
        pytest.param("description", "newdescription", id="update_description"),
        pytest.param("meta", '{"newkey": "newvalue"}', id="update_meta"),
        pytest.param("file_", None, id="no_file")
    ],
)
def test_edit_attachments_by_id_except_file(aclient, project_attachment, update_key, update_value, sample_tiff):
    aclient.put(url_for("apiv2.attachment", id=project_attachment.id), data={update_key: update_value})
    models.db.session.refresh(project_attachment)
    if update_key == "meta":
        assert getattr(project_attachment, update_key) == json.loads(update_value)
    elif update_key == "name" and not update_value:
        assert getattr(project_attachment, update_key) == project_attachment.name
    elif update_key == "file_" and not update_value:
        assert getattr(project_attachment, "extension") == project_attachment.extension
    else:
        assert getattr(project_attachment, update_key) == update_value
    sample_tiff.seek(0)
    assert parse.get_attachment_file(project_attachment.path).read() == sample_tiff.read()


def test_edit_atttachments_file_by_id(aclient, project_attachment, sample_tiff, sample_json):
    sample_json_copy = sample_json.read()
    sample_json.seek(0)
    original_path = project_attachment.path
    original_extension = project_attachment.extension
    original_size = project_attachment.size
    sample_tiff.seek(0)
    assert parse.get_attachment_file(project_attachment.path).read() == sample_tiff.read()
    original_thumbnail_path = parse.get_attachment_image_thumbnail_filepath(project_attachment.path)
    assert parse.get_attachment_file(original_thumbnail_path).read()
    aclient.put(url_for("apiv2.attachment", id=project_attachment.id), data={"file_": (sample_json, "sample.json")})
    models.db.session.refresh(project_attachment)
    assert project_attachment.path != original_path
    assert project_attachment.extension != original_extension
    assert project_attachment.size != original_size
    with pytest.raises(FileNotFoundError):
        parse.get_attachment_file(original_thumbnail_path)
    with pytest.raises(FileNotFoundError):
        parse.get_attachment_file(original_path)
    assert parse.get_attachment_file(project_attachment.path).read() == sample_json_copy


def test_edit_attachments_model_instance_by_id(aclient, project_attachment, mask):
    response = aclient.put(url_for("apiv2.attachment", id=project_attachment.id),
                           data={"target_model_name": models.Mask.model_name})
    assert response.status_code == 200
    models.db.session.refresh(project_attachment)
    assert project_attachment.target_model_name == models.Mask.model_name
    assert project_attachment.target_model_id == mask.id


@pytest.mark.parametrize(
    "update_key, update_value, error",
    [
        pytest.param("meta", "invalid", 'JSONDecodeError', id="invalid_meta"),
        pytest.param("target_model_id", 2, 'LookupError', id="invalid_model_id_only_one_project"),
        pytest.param("target_model_name", 'mask', 'LookupError', id="invalid_model_instance_mask_not_in_database")
    ],
)
def test_unsuccessful_edit_attachments_by_id(aclient, update_key, update_value, error, project_attachment):
    response = aclient.put(url_for("apiv2.attachment", id=project_attachment.id), data={update_key: update_value})
    assert response.status_code == 400
    assert error in response.text
