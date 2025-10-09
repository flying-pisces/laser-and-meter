from maskhub import models
import sqlalchemy
from sqlalchemy import func, Float
from flask import url_for
from operator import gt, lt


def _get_filters(wafer_id, form, include_analysis_filters=True):
    """Converts form input into a bunch of (optional) filters, used both by measurement and analysis"""
    yield models.Wafer.id == wafer_id

    if form.run != -1:
        yield models.Run.id == form.run

    if form.device != -1:
        yield models.Device.id == form.device

    if form.device_group:
        yield models.DeviceGroup.id == form.device_group

    if form.measurement_type not in ("any", -1):
        yield models.Measurement.type == form.measurement_type

    if not include_analysis_filters:
        return

    if form.analysis_function not in (-1, None):
        yield models.Analysis.function_name == form.analysis_function

    if form.analysis_is_latest:
        yield models.Analysis.is_latest.is_(True)

    if form.ignore_operator and form.ignore_threshold and form.analysis_extra_value_key:
        key = form.analysis_extra_value_key
        index = form.analysis_list_index
        operator = dict(gt=gt, lt=lt)[form.ignore_operator]
        if index >= 0:
            yield operator(models.Analysis.output[key][index].cast(
                Float
            ), form.ignore_threshold)
        else:
            yield operator(models.Analysis.output[key].cast(Float), form.ignore_threshold)


def get_measurements(wafer_id, form):
    """Finds all measurement IDs relevant to a wafermap view"""

    # Basic query
    query = models.db.session.query(
        models.Measurement.id,
        models.Measurement.timestamp,
        func.min(models.HeuristicResult.success.cast(sqlalchemy.Integer)),
        models.Die.id,
        models.Die.x,
        models.Die.y,
    )
    query = (
        query.join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .join(models.Device)
        .join(models.Device.device_groups)
        .join(models.Run)
        .join(models.Measurement.heuristic_results, isouter=True)
    )

    # Apply filters from the form
    for f in _get_filters(wafer_id, form, include_analysis_filters=False):
        query = query.filter(f)

    # Order and group
    query = query.order_by(models.Measurement.timestamp.desc())
    query = query.group_by(models.Measurement.id, models.Die.id)
    query = query.distinct()

    # Return a list of dicts
    for id, ts, hr, did, x, y in query.all():
        yield dict(
            id=id,
            timestamp=ts,
            heuristic_result=hr,
            die_id=did,
            coord=(x, y),
            img_url=url_for("frontend.measurement_thumbnail", measurement_id=id),
        )


def analysis_query(wafer_id, form, cols=None):
    """Basic query to fetch analyses"""

    # Basic query
    default_cols = [
        models.Analysis.id,
        models.Analysis.function_name,
        models.Die.id,
        models.Die.x,
        models.Die.y,
    ]

    # Make the query
    query = (
        models.db.session.query(*(cols or default_cols))
        .select_from(models.Analysis)
        .distinct()
        .join(models.measurement_analysis_association)
        .join(models.Measurement, models.measurement_analysis_association.c.measurement_id == models.Measurement.id)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .join(models.Device, models.Measurement.device_id == models.Device.id)
        .join(models.device_device_group_association, models.Device.id == models.device_device_group_association.c.device_id)  # noqa
        .join(models.DeviceGroup, models.device_device_group_association.c.device_group_id == models.DeviceGroup.id)
        .join(models.Run, models.Measurement.run_id == models.Run.id)
    )

    # Apply filters
    for f in _get_filters(wafer_id, form):
        query = query.filter(f)

    # Select the right type of analysis
    query = query.filter(models.Analysis.wafer_id.is_(None))
    if form.analysis_level == "measurement":
        query = query.filter(models.Analysis.die_id.is_(None))
    elif form.analysis_level == "die":
        query = query.filter(models.Analysis.die_id.is_not(None))
    else:
        raise ValueError("Unsupported analysis level")

    # Tidy up and return
    return query
