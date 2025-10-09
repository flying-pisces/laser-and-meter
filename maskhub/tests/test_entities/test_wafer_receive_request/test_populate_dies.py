import pytest
from datetime import datetime, timedelta, timezone
from flask import current_app
from maskhub import models
from maskhub.entities.wafer_receive_request.cloud_jobs.populate_dies import lambda_handler
from maskhub.entities.testsite.utils import wafermap_to_coordinates


@pytest.fixture()
def wafer_receive_request_with_valid_testsite(mask_empty, testsite, wafer_receive_request, lot, wafer):
    lot.wafer_receive_request_id = wafer_receive_request.id
    models.db.session.add(lot)
    models.db.session.commit()
    return wafer_receive_request


def test_populate_dies_cloud_job(mocker, wafer_receive_request_with_valid_testsite):
    mocker.patch(
        "maskhub.entities.wafer_receive_request.cloud_jobs.populate_dies.get_lambda_context",
        current_app.app_context,
    )
    assert models.Die.query.count() == 0
    wafer_receive_request_with_valid_testsite.received_date = datetime.now(timezone.utc)
    models.db.session.add(wafer_receive_request_with_valid_testsite)
    models.db.session.commit()
    lambda_handler(None, None)
    assert models.Die.query.count() == 4
    testsite = wafer_receive_request_with_valid_testsite.validation_lot.mask.testsite
    die_coords = wafermap_to_coordinates(testsite)
    dies = models.Die.query.all()
    wafer = wafer_receive_request_with_valid_testsite.wafers[0]
    for d, coords in zip(dies, die_coords):
        assert d.name == f"Die_{coords[0]}_{coords[1]}"
        assert d.x == coords[0]
        assert d.y == coords[1]
        assert d.wafer_id == wafer.id


def test_no_dies_populated_if_no_receive_date_within_specified_timeframe(mocker, wafer_receive_request_with_valid_testsite):
    mocker.patch(
        "maskhub.entities.wafer_receive_request.cloud_jobs.populate_dies.get_lambda_context",
        current_app.app_context,
    )
    assert models.Die.query.count() == 0
    wafer_receive_request_with_valid_testsite.received_date = datetime.now(timezone.utc) - timedelta(hours=1, minutes=30)
    models.db.session.add(wafer_receive_request_with_valid_testsite)
    models.db.session.commit()
    lambda_handler(None, None)
    assert models.Die.query.count() == 0
