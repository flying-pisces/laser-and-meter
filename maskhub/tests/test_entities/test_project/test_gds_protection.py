from maskhub import models
from flask import url_for
from tests import TEST_DATA_PATH


def test_gds_can_upload_under_non_protected_project_mask(aclient, user):
    project_data = dict(name="testproject", owner_id=user.id, is_protected=False)
    project_resp = aclient.post(url_for("apiv2.projects"), data=project_data)

    mask_data = dict(name="testmask", project_id=project_resp.json.get("id"))
    mask_resp = aclient.post(url_for("apiv2.masks"), data=mask_data)

    gds_data = dict(gds=(open(TEST_DATA_PATH / "example.gds", "rb"), ("example.gds")))
    response = aclient.post(
        url_for("apiv2.mask_gds", id=mask_resp.json.get("id")), data=gds_data
    )

    mask = models.Mask.query.filter(models.Mask.id == 1).one()
    assert response.status_code == 200
    assert mask.has_gds


def test_gds_cannot_upload_under_protected_project_mask(aclient, user):
    project_data = dict(name="testproject", owner_id=user.id, is_protected=True)
    project_resp = aclient.post(url_for("apiv2.projects"), data=project_data)

    mask_data = dict(name="testmask", project_id=project_resp.json.get("id"))
    mask_resp = aclient.post(url_for("apiv2.masks"), data=mask_data)

    gds_data = dict(gds=(open(TEST_DATA_PATH / "example.gds", "rb"), ("example.gds")))
    response = aclient.post(
        url_for("apiv2.mask_gds", id=mask_resp.json.get("id")), data=gds_data
    )

    assert (
        "Cannot post GDS to a mask under a protected project"
        in response.data.decode("utf-8")
    )
    assert response.status_code == 400
