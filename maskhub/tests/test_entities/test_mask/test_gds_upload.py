from flask import url_for
from maskhub import models
from tests import TEST_DATA_PATH


def test_gds_upload(app, aclient):
    """Test an upload"""
    # Create a project
    project = aclient.post(
        url_for("apiv2.projects"),
        data=dict(name="testproject", owner_id="1", is_protected=False),
    ).json

    # Edit the project
    project = aclient.put(
        url_for("apiv2.project", id=project["id"], owner_id="1"),
        data=dict(name="testproject_edited"),
    ).json

    # Check the project is configured
    assert project["name"] == "testproject_edited"

    # Create a mask
    mask = aclient.post(url_for("apiv2.masks"), data=dict(name="testmask", project_id=project["id"])).json

    # Check the mask is configured
    assert mask["name"] == "testmask"

    data = dict(gds=(open(TEST_DATA_PATH / "example.gds", "rb")))
    upload = aclient.post(url_for("apiv2.mask_gds", id=mask["id"]), data=data)
    assert upload.status_code == 200

    # Get the mask back down and check that has_gds is set
    mask = aclient.get(url_for("apiv2.mask", id=mask["id"])).json
    assert mask["has_gds"] is True

    # Check that we have some cells
    cells = aclient.get(url_for("apiv2.mask_cells", id=mask["id"])).json
    assert len(cells) > 0


def test_dimensions(app, client, database, mask):
    """Test that we are getting dimensions correctly"""
    mask = models.Mask.query.get(1)
    assert mask.width == 1000
    assert mask.height == 1000
