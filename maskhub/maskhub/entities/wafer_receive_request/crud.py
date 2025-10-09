from datetime import datetime, timedelta, timezone
from flask import request
from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.upsert import upsert
from sqlalchemy import or_


def create_wafer_receive_request_from_form(form=None):
    form = form or request.form
    validation_lot_id = int(_get_form_value(form, "validation_lot_id"))
    validation_lot = models.ValidationLot.query.get(validation_lot_id)
    _validate_validation_lot_requirements(validation_lot)
    estimated_arrival_date = _get_form_value(form, "estimated_arrival_date")
    obj = models.WaferReceiveRequest(
        description=_get_form_value(form, "description"),
        validation_lot_id=int(_get_form_value(form, "validation_lot_id")),
        estimated_arrival_date=datetime.strptime(estimated_arrival_date, "%Y-%m-%d")
        if isinstance(estimated_arrival_date, str)
        else estimated_arrival_date,
        foundry=_get_form_value(form, "foundry"),
        tracking_id=_get_form_value(form, "tracking_id"),
        vendor_lot_name=_get_form_value(form, "vendor_lot_name"),
        maskhub_user_id=get_current_user().id,
        updated_maskhub_user_id=get_current_user().id,
    )
    models.db.session.add(obj)
    models.db.session.flush()

    return _update_wafer_lots_from_wrr(form, obj)


def edit_wafer_receive_request_from_form(form=None, wrr: models.WaferReceiveRequest = None):
    form = request.form
    validation_lot_id = int(_get_form_value(form, "validation_lot_id"))
    validation_lot = models.ValidationLot.query.get(validation_lot_id)
    _validate_validation_lot_requirements(validation_lot)
    estimated_arrival_date = _get_form_value(form, "estimated_arrival_date")

    old_wrr_wafers = list(wrr.wafers)
    old_wrr_lot = old_wrr_wafers[0].lot if old_wrr_wafers else None

    wrr.description = _get_form_value(form, "description")
    wrr.validation_lot_id = int(_get_form_value(form, "validation_lot_id"))
    wrr.estimated_arrival_date = (
        datetime.strptime(estimated_arrival_date, "%Y-%m-%d") if isinstance(estimated_arrival_date, str) else estimated_arrival_date
    )
    wrr.foundry = _get_form_value(form, "foundry")
    wrr.tracking_id = _get_form_value(form, "tracking_id")
    wrr.vendor_lot_name = _get_form_value(form, "vendor_lot_name")
    wrr.updated_date = datetime.now(timezone.utc)
    wrr.updated_maskhub_user_id = get_current_user().id
    models.db.session.add(wrr)
    models.db.session.flush()

    return _update_wafer_lots_from_wrr(form, wrr, old_wrr_lot, old_wrr_wafers)


def _validate_validation_lot_requirements(validation_lot: models.ValidationLot):
    if not validation_lot:
        raise LookupError("Validation Lot ID not found in database.")
    if not validation_lot.mask.testsite:
        raise LookupError(
            "Mask for the selected validation lot ID is not associated with a testsite.",
        )


def _update_wafer_lots_from_wrr(
    form=None, wrr: models.WaferReceiveRequest = None, old_wrr_lot: models.Lot = None, old_wrr_wafers: list[models.Wafer] = []
):
    form = form or request.form
    lot = upsert(models.Lot, {"project_id": wrr.validation_lot.mask.project.id, "name": wrr.vendor_lot_name}, "name", "project_id")

    new_wafers = []
    for idx, wn in enumerate(_get_form_value(form, "wafer_names")):
        new_wafers.append(
            upsert(
                models.Wafer,
                {
                    "lot_id": lot.id,
                    "name": wn,
                    "slot": (idx + 1),
                    "wafer_receive_request_id": wrr.id,
                    "validation_lot_name": wrr.validation_lot.name,
                },
                "lot_id",
                "name",
            )
        )

    if old_wrr_wafers:
        new_wafer_ids = [w.id for w in new_wafers]
        wafers_to_delete = (
            models.Wafer.query.outerjoin(models.Die, models.Die.wafer_id == models.Wafer.id)
            .outerjoin(models.measurement_associations, models.measurement_associations.c.die_id == models.Die.id)
            .outerjoin(models.Measurement, models.measurement_associations.c.measurement_id == models.Measurement.id)
            .filter(models.Wafer.wafer_receive_request_id == wrr.id)
            .filter(models.Wafer.id.not_in(new_wafer_ids))
            .filter(or_(models.Wafer.meta == "null", models.Wafer.meta == "{}", models.Wafer.meta.is_(None)))
            .filter(models.Measurement.id.is_(None))
            .filter(models.Wafer.timestamp <= wrr.created_date + timedelta(minutes=15))
            .distinct()
            .all()
        )
        wafer_ids_to_delete = [w.id for w in wafers_to_delete]
        if wafer_ids_to_delete:
            models.db.session.query(models.Die).filter(models.Die.wafer_id.in_(wafer_ids_to_delete)).delete(synchronize_session=False)
            models.db.session.query(models.Wafer).filter(models.Wafer.id.in_(wafer_ids_to_delete)).delete(synchronize_session=False)

    if old_wrr_lot and old_wrr_lot != lot and len(old_wrr_lot.wafers) == 0:
        models.db.session.delete(old_wrr_lot)

    models.db.session.commit()
    return wrr


def _get_form_value(form, field_name):
    try:
        if field_name == "wafer_names":
            return list(dict.fromkeys(w_id.strip() for w_id in getattr(form, field_name).data.split(",")))
        return getattr(form, field_name).data
    except AttributeError:
        if field_name == "wafer_names":
            return list(dict.fromkeys(w_id.strip() for w_id in form.get(field_name, "").split(",")))
        return form.get(field_name, None)
