"""
The new API for pushing masks to MES uses mask names, removing the need for
MES IDs on newly created masks.

Existing MES IDs are preserved to maintain wafer product name consistency
and to prevent unintended updates, even if the records are no longer editable in the UI.

This test ensures that:
- New masks use the mask name instead of a MES ID.
- Existing masks retain their original MES IDs and remain unchanged when edited.
"""

import pytest
from flask import url_for
from maskhub import models


@pytest.fixture()
def mask_with_mes_id(project):
    mask = models.Mask(project_id=project.id, name="mes-id-mask", mes_id="MESIDMask")
    models.db.session.add(mask)
    models.db.session.commit()
    return mask


@pytest.fixture()
def mask_without_mes_id(project):
    mask = models.Mask(project_id=project.id, name="no-mes-id-mask")
    models.db.session.add(mask)
    models.db.session.commit()
    return mask


def test_mes_id_defaults_and_updates_to_mask_name_on_new_mask(aclient, project, ignored_csrf):
    assert models.Mask.query.count() == 0

    data = {
        "project_id": project.id,
        "name": "new-mask",
    }
    response = aclient.post(url_for("frontend.mask_new"), data=data)
    assert response.status_code == 302
    assert models.Mask.query.count() == 1
    mask = models.Mask.query.get(1)
    assert mask.mes_id == mask.name

    new_mask_name = "edited"
    data["name"] = new_mask_name
    response = aclient.post(url_for("frontend.mask_edit", mask_id=mask.id), data=data)
    assert response.status_code == 302
    models.db.session.refresh(mask)
    assert mask.mes_id == new_mask_name


def test_mes_id_remains_same_after_editing_existing_mask(aclient, mask_with_mes_id, ignored_csrf):
    edited_mask_name = "edited_mask_name"
    data = {
        "project_id": mask_with_mes_id.project_id,
        "name": edited_mask_name,
    }
    response = aclient.post(url_for("frontend.mask_edit", mask_id=mask_with_mes_id.id), data=data)
    assert response.status_code == 302
    models.db.session.refresh(mask_with_mes_id)
    assert mask_with_mes_id.name == edited_mask_name
    assert mask_with_mes_id.mes_id != edited_mask_name


def test_non_mes_id_mask_inherits_mask_name_when_edited(aclient, mask_without_mes_id, ignored_csrf):
    edited_mask_name = "edited_mask_name"
    data = {
        "project_id": mask_without_mes_id.project_id,
        "name": edited_mask_name,
    }
    response = aclient.post(url_for("frontend.mask_edit", mask_id=mask_without_mes_id.id), data=data)
    assert response.status_code == 302
    models.db.session.refresh(mask_without_mes_id)
    assert mask_without_mes_id.name == edited_mask_name
    assert mask_without_mes_id.mes_id == edited_mask_name
