import pytest
from flask import url_for
from maskhub import models
from werkzeug.datastructures import MultiDict


@pytest.fixture()
def wrr_with_three_wafers(wafer_receive_request, lot):
    wafer_1 = models.Wafer(lot_id=lot.id, name="wafer_1")
    wafer_2 = models.Wafer(lot_id=lot.id, name="wafer_2")
    wafer_3 = models.Wafer(lot_id=lot.id, name="wafer_3")

    wafer_receive_request.wafers = [wafer_1, wafer_2, wafer_3]

    models.db.session.add_all([wafer_1, wafer_2, wafer_3, wafer_receive_request])
    models.db.session.commit()

    return wafer_receive_request


def test_wafer_slot_update_endpoint(aclient, wrr_with_three_wafers):
    slots = [5, 7, 4]
    form_data = MultiDict([("wafer_id", str(w_id.id)) for w_id in wrr_with_three_wafers.wafers] + [("slot", str(slot)) for slot in slots])

    response = aclient.post(
        url_for("frontend.wafer_receive_request_update_wafer_slots", wafer_receive_request_id=wrr_with_three_wafers.id), data=form_data
    )
    assert response.status_code == 302
    assert [w.slot for w in wrr_with_three_wafers.wafers] == slots


def test_wafer_slot_update_endpoint_fails_for_non_valid_user(
    aclient,
    wrr_with_three_wafers,
):
    user = models.MaskhubUser.query.get(1)
    user.name = "Dummy"
    models.db.session.add(user)
    models.db.session.commit()

    form_data = MultiDict(
        [("wafer_id", str(w_id.id)) for w_id in wrr_with_three_wafers.wafers] + [("slot", str(slot)) for slot in [1, 2, 3]]
    )

    response = aclient.post(
        url_for("frontend.wafer_receive_request_update_wafer_slots", wafer_receive_request_id=wrr_with_three_wafers.id), data=form_data
    )
    assert response.status_code == 302
    assert [w.slot for w in wrr_with_three_wafers.wafers] == [None, None, None]
