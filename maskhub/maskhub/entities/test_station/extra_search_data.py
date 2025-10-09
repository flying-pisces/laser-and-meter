import datetime
from sqlalchemy import func
from maskhub import models
from sqlalchemy.orm import joinedload, lazyload, selectinload, load_only


def load_latest(parent, parent_ids, child, relation):
    """Load the latest children"""
    for parent_id in parent_ids:
        query = child.query.filter(relation == parent_id)
        query = query.options(load_only(child.id))
        query = query.order_by(child.timestamp.desc())
        query = query.limit(1)
        query = query.options(lazyload("*"))
        result = query.one_or_none()
        if result:
            yield result.id


def get_latest_measurements(ids):
    """Efficiently fetches the necessary parts of latest measurements"""
    measurement_ids = load_latest(
        models.TestStation, ids, models.Measurement, models.Measurement.teststation_id
    )
    query = models.Measurement.query.filter(models.Measurement.id.in_(measurement_ids))
    query = query.options(lazyload("*"))
    query = query.options(
        joinedload(models.Measurement.devices),
        joinedload(models.Measurement.run).joinedload(models.Run.project),
        joinedload(models.Measurement.dies)
        .joinedload(models.Die.wafer)
        .joinedload(models.Wafer.lot),
        joinedload(models.Measurement.devices).joinedload(models.Device.cell),
        selectinload(models.Measurement.heuristic_results).joinedload(
            models.HeuristicResult.heuristic
        ),
    )
    return {m.teststation.id: m for m in query.all()}


def get_latest_heartbeats(ids):
    """Efficiently fetches the necessary parts of latest heartbeats"""
    heartbeat_ids = load_latest(
        models.TestStation, ids, models.Heartbeat, models.Heartbeat.teststation_id
    )
    query = models.Heartbeat.query.filter(models.Heartbeat.id.in_(heartbeat_ids))
    query = query.options(lazyload("*"))
    return {m.teststation.id: m for m in query.all()}


def get_latest_spc_run(ids):
    subquery = (
        models.Measurement.query.join(
            models.Run, models.Measurement.run_id == models.Run.id
        )
        .join(
            models.TestStation,
            models.Measurement.teststation_id == models.TestStation.id,
        )
        .filter(models.Run.is_spc.is_(True))
        .filter(models.TestStation.id.in_(ids))
        .with_entities(
            models.Measurement.teststation_id.label("test_id"),
            func.max(models.Run.id).label("run_id"),
        )
        .group_by(models.Measurement.teststation_id)
        .subquery()
    )

    result = (
        models.Run.query.join(subquery, models.Run.id == subquery.c.run_id)
        .with_entities(
            models.Run.id.label("run_id"), models.Run.timestamp, subquery.c.test_id
        )
        .all()
    )

    latest_spc_run_data = {}

    for row in result:
        _, timestamp, teststation_id = row[0], row[1], row[2]
        spc_days_overdue = models.TestStation.query.get_or_404(
            teststation_id
        ).spc_days_overdue

        spc_date_threshold = None

        if spc_days_overdue:
            spc_date_threshold = datetime.datetime.now() - datetime.timedelta(
                days=spc_days_overdue
            )

        overdue_flag = False
        if spc_date_threshold and timestamp <= spc_date_threshold:
            overdue_flag = True

        latest_spc_run_data[teststation_id] = {
            "last_spc_run_timestamp": timestamp,
            "overdue": overdue_flag,
        }

    return latest_spc_run_data
