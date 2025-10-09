import pytest
from maskhub import models
from flask import url_for


@pytest.fixture()
def chip_form(chip, subassembly, subdie, second_die, ignored_csrf):
    """Creates dummy standard test form"""
    return {
        "description": "This is different description",
        "subassembly_id": subassembly.id,
        "subdie_id": subdie.id,
        "die_id": second_die.id,
        "status": "Active",
    }


@pytest.mark.parametrize(
    "api_url, response_code",
    [
        pytest.param("apiv2.chips", 200, id="API_create"),
        pytest.param("frontend.chip_new", 302, id="frontend_create"),
    ],
)
def test_chip_create_new(aclient, chip_form, api_url, response_code):
    assert models.Chip.query.count() == 1
    response = aclient.post(url_for(api_url), data=chip_form)
    assert response.status_code == response_code
    assert models.Chip.query.count() == 2


def test_chip_edit(aclient, chip, ignored_csrf, database, mask):
    changed = {
        "description": "This is a changed description",
    }

    response = aclient.post(
        url_for("frontend.chip_edit", chip_id=chip.id),
        data=changed,
    )

    assert response.status_code == 302
    after = models.Chip.query.get(chip.id)
    assert after.id == chip.id
    assert after.name == chip.name
    assert after.description == "This is a changed description"


def test_chip_put(aclient, chip, ignored_csrf, database, mask):
    changed = {
        "description": "This is a changed description",
    }

    response = aclient.put(
        url_for("apiv2.chip", id=chip.id),
        data=changed,
    )
    assert response.status_code == 200
    after = models.Chip.query.get(chip.id)
    assert after.id == chip.id
    assert after.name == chip.name
    assert after.description == "This is a changed description"


def test_chip_delete(aclient, chip, ignored_csrf, database, mask):
    response = aclient.delete(
        url_for("apiv2.chip", id=chip.id),
    )
    assert response.status_code == 200
    assert models.Chip.query.count() == 0


def test_chip_get(aclient, chip, ignored_csrf, database, mask):
    response = aclient.get(
        url_for("apiv2.chip", id=chip.id),
    )
    assert response.status_code == 200
    assert response.json.get("id") == chip.id


def test_chip_mes_sync_add_chip(
    aclient, wafer, second_die, subdie, mask_empty, chip, ignored_csrf, database, mask
):
    assert models.Chip.query.count() == 1
    data = {
        "wafer_id": wafer.name,
        "die_x": second_die.x,
        "die_y": second_die.y,
        "subdie_mes_id": subdie.mes_id,
        "mh_mask_id": mask_empty.id,
        "chip_status": "Active",
        "subassembly_name": None,
    }
    response = aclient.post(
        url_for("apiv2.chip_mes_sync"),
        data=data,
    )

    assert response.status_code == 200
    assert models.Chip.query.count() == 2


def test_chip_mes_sync_edit_chip(
    aclient,
    wafer,
    die,
    subdie,
    mask_empty,
    subassembly,
    second_chip,
    ignored_csrf,
    database,
    mask,
):
    assert models.Chip.query.count() == 1
    assert models.Chip.query.get(second_chip.id).status == "Active"
    assert models.Chip.query.get(second_chip.id).subassembly_id is None
    data = {
        "wafer_id": wafer.name,
        "die_x": die.x,
        "die_y": die.y,
        "subdie_mes_id": subdie.mes_id,
        "mh_mask_id": mask_empty.id,
        "chip_status": "Issued",
        "subassembly_name": subassembly.container_name,
    }
    response = aclient.post(
        url_for("apiv2.chip_mes_sync"),
        data=data,
    )

    assert response.status_code == 200
    assert models.Chip.query.count() == 1
    assert models.Chip.query.get(second_chip.id).status == "Issued"
    assert models.Chip.query.get(second_chip.id).subassembly_id == subassembly.id
