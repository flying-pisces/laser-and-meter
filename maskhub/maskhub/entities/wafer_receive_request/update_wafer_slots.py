from flask import flash, redirect, request, url_for
from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend.filters import VALIDATION_LOT_ADMIN_LIST
from maskhub.entities.wafer_receive_request.mes import update_wafer_receive_request_in_mes
from datetime import datetime, timezone


def update_wafer_slots(wafer_receive_request_id: int) -> None:
    if get_current_user().name not in VALIDATION_LOT_ADMIN_LIST:
        flash("You do not have permissions to update the wafer slots for this request.", category="warning")
        return redirect(url_for("frontend.waferreceiverequest", waferreceiverequest_id=wafer_receive_request_id))

    form = request.form
    wafer_receive_request = models.WaferReceiveRequest.query.get_or_404(wafer_receive_request_id)

    if wafer_receive_request.received_date:
        flash(
            "The wafer receive request has been completed. Contact the Data Ops Software team (data@psiquantum.com) for assistance.",
            category="danger",
        )
        return redirect(url_for("frontend.waferreceiverequest", waferreceiverequest_id=wafer_receive_request_id))

    try:
        wafer_ids = form.getlist("wafer_id")
        slots = form.getlist("slot")

        if wafer_ids and slots:
            wafer_slot_pairs = list(zip(wafer_ids, slots))

            for wafer in wafer_receive_request.wafers:
                wafer.slot = None

            wafer_slots_to_update = []
            for wafer_id, slot in wafer_slot_pairs:
                wafer = models.Wafer.query.get_or_404(wafer_id)
                wafer.slot = slot
                wafer_slots_to_update.append(wafer)

            models.db.session.add_all(wafer_slots_to_update)
            wafer_receive_request.updated_date = datetime.now(timezone.utc)
            wafer_receive_request.updated_maskhub_user_id = get_current_user().id
            models.db.session.add(wafer_receive_request)
            models.db.session.commit()
            update_wafer_receive_request_in_mes(wafer_receive_request)
            flash("Updated wafer slots for the wafer receive request.")
    except Exception as e:
        flash(f"There was an error updating slots on the request: {str(e)}.", category="danger")

    return redirect(url_for("frontend.waferreceiverequest", waferreceiverequest_id=wafer_receive_request_id))
