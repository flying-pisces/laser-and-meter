import pytest
from datetime import datetime
from flask import url_for
from maskhub import models
from maskhub.entities.wafer_receive_request.crud import _validate_validation_lot_requirements
from maskhub.entities.wafer_receive_request.enums import Foundries
from sqlalchemy.orm.attributes import flag_modified


@pytest.mark.parametrize(
    "validation_lot_id",
    [pytest.param(1, id="no_testsite_tied_to_the_validation_lot"), pytest.param(2, id="validation_lot_id_not_found_in_database")],
)
def test_validation_lot_validation(validation_lot, validation_lot_id):
    with pytest.raises(LookupError):
        validation_lot_by_id = models.ValidationLot.query.get(validation_lot_id)
        if validation_lot_by_id:
            validation_lot.mask.testsite = None
        _validate_validation_lot_requirements(validation_lot_by_id)


def test_create_wafer_receive_request(aclient, validation_lot):
    assert models.WaferReceiveRequest.query.count() == 0
    assert models.Lot.query.count() == 0
    assert models.Wafer.query.count() == 0

    data = {
        "description": "A dummy description",
        "validation_lot_id": validation_lot.id,
        "estimated_arrival_date": "2025-06-25",
        "vendor_lot_name": "dummy_vendor_lot",
        "tracking_id": "123456789",
        "foundry": Foundries.ligentec.value,
        "wafer_names": "1, 2, 3",
    }

    response = aclient.post(url_for("apiv2.wafer_receive_requests"), data=data)
    assert response.status_code == 200
    assert models.WaferReceiveRequest.query.count() == 1
    assert models.Lot.query.count() == 1
    assert models.Wafer.query.count() == 3

    wrr = models.WaferReceiveRequest.query.get(response.json["id"])

    for arg in data:
        if arg == "estimated_arrival_date":
            assert getattr(wrr, arg) == datetime.strptime(data[arg], "%Y-%m-%d")
        elif arg != "wafer_names":
            assert getattr(wrr, arg) == data[arg]


def test_edit_wafer_receive_request_lot_wafer_with_meta(aclient, validation_lot, wafer_receive_request):
    assert models.WaferReceiveRequest.query.count() == 1
    assert models.Lot.query.count() == 1
    assert models.Wafer.query.count() == 1
    assert wafer_receive_request.vendor_lot_name != "dummy_vendor_lot"

    data = {
        "description": "A dummy description",
        "validation_lot_id": validation_lot.id,
        "estimated_arrival_date": "2025-06-25",
        "vendor_lot_name": "dummy_vendor_lot",
        "tracking_id": "new dummy",
        "foundry": Foundries.ligentec.value,
        "wafer_names": "1, 2, 3",
    }

    for arg in data:
        if arg == "estimated_arrival_date":
            assert not getattr(wafer_receive_request, arg) == datetime.strptime(data[arg], "%Y-%m-%d")
        elif arg != "wafer_names" and arg != "validation_lot_id":
            assert not getattr(wafer_receive_request, arg) == data[arg]

    response = aclient.put(url_for("apiv2.wafer_receive_request", id=wafer_receive_request.id), data=data)
    assert response.status_code == 200
    assert models.WaferReceiveRequest.query.count() == 1
    assert models.Lot.query.count() == 2
    assert models.Wafer.query.count() == 4

    for arg in data:
        if arg == "estimated_arrival_date":
            assert getattr(wafer_receive_request, arg) == datetime.strptime(data[arg], "%Y-%m-%d")
        elif arg != "wafer_names":
            assert getattr(wafer_receive_request, arg) == data[arg]


def test_edit_wafer_receive_request_lot_wafer_no_meta(aclient, validation_lot, wafer_receive_request):
    data = {
        "description": "A dummy description",
        "validation_lot_id": validation_lot.id,
        "estimated_arrival_date": "2025-06-25",
        "vendor_lot_name": "dummy_vendor_lot",
        "tracking_id": "new dummy",
        "foundry": Foundries.ligentec.value,
        "wafer_names": "1, 2, 3",
    }

    # Delete meta from wafer so it and the corresponding lot gets deleted after wrr edit
    wafers = models.Wafer.query.all()
    for wafer in wafers:
        wafer.meta = {}
        flag_modified(wafer, "meta")
        models.db.session.add(wafer)
        models.db.session.commit()

    response = aclient.put(url_for("apiv2.wafer_receive_request", id=wafer_receive_request.id), data=data)
    assert response.status_code == 200
    assert models.WaferReceiveRequest.query.count() == 1
    assert models.Lot.query.count() == 1
    assert models.Wafer.query.count() == 3

    for arg in data:
        if arg == "estimated_arrival_date":
            assert getattr(wafer_receive_request, arg) == datetime.strptime(data[arg], "%Y-%m-%d")
        elif arg != "wafer_names":
            assert getattr(wafer_receive_request, arg) == data[arg]
