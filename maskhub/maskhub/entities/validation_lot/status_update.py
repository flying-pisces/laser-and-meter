from flask import flash, redirect, url_for
from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.entities.validation_lot.enums import Statuses


def update_validation_lot_status(validation_lot: models.ValidationLot, status: str, gated_reason: str):
    validation_lot_wrrs = validation_lot.wafer_receive_requests

    if validation_lot_wrrs and any(wrr.received_date for wrr in validation_lot_wrrs) and status != Statuses.delivered.value:
        flash(
            f"Cannot update the status to anything other than {Statuses.delivered.value}. A wafer received request has already been received for the validation lot.",  # noqa
            category="warning",
        )
        return redirect(url_for("frontend.validationlot", validationlot_id=validation_lot.id))

    if validation_lot_wrrs and status in [Statuses.gating.value, Statuses.planning.value]:
        flash(f"Cannot update status to {status}. Validation lot already has wafer receive requests created for it.", category="warning")
        return redirect(url_for("frontend.validationlot", validationlot_id=validation_lot.id))

    if status == Statuses.gating.value:
        validation_lot.status = status
        status_change = models.ValidationLotStatusChange(
            status=status, validation_lot_id=validation_lot.id, user_id=get_current_user().id, gated_reason=gated_reason
        )
    else:
        validation_lot.status = status
        status_change = models.ValidationLotStatusChange(status=status, validation_lot_id=validation_lot.id, user_id=get_current_user().id)
    try:
        models.db.session.add(validation_lot)
        models.db.session.add(status_change)
        models.db.session.commit()
        flash(f"Assigned status {status} to validation lot.")
    except Exception as e:
        models.db.session.rollback()
        flash(str(e), category="warning")
    return redirect(url_for("frontend.validationlot", validationlot_id=validation_lot.id))
