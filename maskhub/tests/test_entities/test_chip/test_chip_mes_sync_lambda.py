from flask import current_app, url_for
import pytest
from copy import deepcopy

from maskhub import models
from maskhub.entities.chip.api import _create_new_chip
from maskhub.entities.chip.cloud_jobs.update_chips_sync_mes import lambda_handler


@pytest.fixture
def chip_records_to_ingest(
    wafer,
    die,
    second_die,
    second_subdie,
    third_die,
    subdie,
    subassembly,
    mask_empty,
    mask_empty_no_testsite,
):
    return [
        dict(
            wafer_id=wafer.name,
            die_x=die.x,
            die_y=die.y,
            subdie_mes_id=subdie.mes_id,
            mh_mask_id=mask_empty.id,
            chip_status="Issued",
            subassembly_name=subassembly.container_name,
        ),
        dict(
            wafer_id=wafer.name,
            die_x=second_die.x,
            die_y=second_die.y,
            subdie_mes_id=second_subdie.mes_id,
            mh_mask_id=mask_empty_no_testsite.id,
            chip_status="Issued",
            subassembly_name=subassembly.container_name,
        ),
        dict(
            wafer_id=wafer.name,
            die_x=third_die.x,
            die_y=third_die.y,
            subdie_mes_id=subdie.mes_id,
            mh_mask_id=mask_empty.id,
            chip_status="Issued",
            subassembly_name=subassembly.container_name,
        ),
    ]


def test_chip_record_uploads(mocker, database, aclient, chip_records_to_ingest):
    assert not models.Chip.query.count()
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.get_chips_from_mes",
        return_value=chip_records_to_ingest,
    )
    mocker.patch("maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.requests", aclient)
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes._get_chip_url",
        return_value=url_for("apiv2.chip_mes_sync"),
    )
    lambda_handler(None, None)
    assert models.Chip.query.count() == len(chip_records_to_ingest)
    chips = models.Chip.query.all()

    for chip in chips:
        assert chip.status == "Issued"
        assert chip.subassembly is not None


def test_chip_records_updates(mocker, database, aclient, chip_records_to_ingest, user):
    assert models.Chip.query.count() == 0
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.get_chips_from_mes",
        return_value=chip_records_to_ingest,
    )
    mocker.patch("maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.requests", aclient)
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes._get_chip_url",
        return_value=url_for("apiv2.chip_mes_sync"),
    )
    mocker.patch("maskhub.entities.chip.api.get_current_user", return_value=user)

    for record in chip_records_to_ingest:
        data = deepcopy(record)
        data["subassembly_name"] = None
        data["chip_status"] = "Active"
        _create_new_chip(data)

    assert models.Chip.query.count() == 3

    lambda_handler(None, None)

    chips = models.Chip.query.all()

    for chip in chips:
        assert chip.status == "Issued"
        assert chip.subassembly is not None


def test_chip_records_combination(mocker, database, aclient, chip_records_to_ingest, user):
    assert not models.Chip.query.count()
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.get_chips_from_mes",
        return_value=chip_records_to_ingest,
    )
    mocker.patch("maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.requests", aclient)
    mocker.patch("maskhub.entities.chip.api.get_current_user", return_value=user)

    record_to_update = chip_records_to_ingest[0]

    data = deepcopy(record_to_update)
    data["subassembly_name"] = None
    data["chip_status"] = "Active"
    chip = _create_new_chip(data)
    chip_record_id = chip.id

    assert models.Chip.query.count() == 1

    lambda_handler(None, None)

    assert models.Chip.query.count() == 3

    updated_chip = models.Chip.query.get(chip_record_id)

    assert updated_chip.status == record_to_update["chip_status"]
    assert updated_chip.subassembly_id is not None


def test_chip_records_create_die_upload(mocker, aclient, chip_records_to_ingest, user):
    assert not models.Chip.query.count()

    assert models.Die.query.count() == 3
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch(
        "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.get_chips_from_mes",
        return_value=chip_records_to_ingest,
    )
    mocker.patch("maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.requests", aclient)
    mocker.patch("maskhub.entities.chip.api.get_current_user", return_value=user)

    record_to_update = chip_records_to_ingest[0]

    data = deepcopy(record_to_update)
    data["die_x"] = 10
    data["die_y"] = 10

    chip = _create_new_chip(data)
    chip_record_id = chip.id

    assert models.Chip.query.count() == 1

    assert models.Die.query.count() == 4

    updated_chip = models.Chip.query.get(chip_record_id)
    assert updated_chip.die.x == 10
    assert updated_chip.die.y == 10
