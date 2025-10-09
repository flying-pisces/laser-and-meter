import pytest
from flask import url_for
from maskhub import models
from urllib.parse import urlsplit


@pytest.fixture
def ignored_csrf(mocker):
    mocker.patch("flask_wtf.csrf.validate_csrf", return_value=None)


@pytest.mark.parametrize(
    "data, error_msg",
    [
        (dict(name=""), "Project name is required"),
        (dict(name="testproject", owner_id=999), "Must be a valid maskhub user ID"),
    ],
)
def test_invalid_project_data_submission(aclient, data, error_msg):
    response = aclient.post(url_for("frontend.project_new"), data=data)
    assert error_msg in response.data.decode("utf-8")


def test_valid_project_data_redirection_to_legal_form(aclient, user, ignored_csrf):
    data = dict(name="testproject", owner_id=user.id)
    response = aclient.post(url_for("frontend.project_new"), data=data)
    assert response.status_code == 200
    assert (
        "Has this MaskHub project been approved by PsiQ Legal?"
        in response.data.decode("utf-8")
    )


@pytest.mark.parametrize(
    "data, protected_status",
    [
        (dict(name="testproject", owner_id=1, not_approved=True), True),
        (dict(name="testproject", owner_id=1, approved=True), False),
    ],
)
def test_valid_project_creation_and_redirection_post_legal_form(
    aclient, ignored_csrf, data, protected_status
):
    response = aclient.post(url_for("frontend.project_new"), data=data)
    assert response.status_code == 302
    assert urlsplit(response.location).path == "/projects/1"

    project = models.Project.query.filter(models.Project.id == 1).one()
    assert project.name == data["name"]
    assert project.owner_id == data["owner_id"]
    assert project.is_protected == protected_status


def test_get(aclient, project):
    """Test getting a project by name"""
    response = aclient.get(url_for("apiv2.projects", name="testproject"))
    projects = response.json
    assert len(projects) == 1
    assert projects[0]["name"] == "testproject"
