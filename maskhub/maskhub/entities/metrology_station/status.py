import datetime

from sqlalchemy import desc
import sqlalchemy

from maskhub import models
from maskhub.entities.metrology_request.utils import convert_local_to_utc


def record_update_from_station(station, status_code, status, timestamp, timezone):
    station_update = models.MetrologyStationUpdate(
        station_name=station.name,
        station=station,
        status_code=status_code,
        status=status,
        timestamp=convert_local_to_utc(timestamp, timezone),
    )
    models.db.session.add(station_update)
    return station_update


def record_station_update_from_step(station, status, time=None):
    timestamp = time if time is None else datetime.datetime.utcnow()
    status_code = _get_standby_or_productive(station)

    station_update = models.MetrologyStationUpdate(
        station_name=station.name,
        station=station,
        status_code=status_code,
        status=status,
        timestamp=timestamp,
    )
    models.db.session.add(station_update)

    maybe_update_station(station, station_update)


def most_recent_station_status(station):
    return (
        models.db.session.query(models.MetrologyStationUpdate)
        .join(models.MetrologyStation)
        .filter(models.MetrologyStationUpdate.station == station)
        .order_by(desc(models.MetrologyStationUpdate.timestamp))
        .first()
    )


def maybe_update_station(
    station: models.MetrologyStation, station_update: models.MetrologyStationUpdate
):
    most_recent_status = most_recent_station_status(station)

    if (
        most_recent_status is None
        or most_recent_status.timestamp <= station_update.timestamp
    ):
        station.status_code = station_update.status_code
        station.status = station_update.status
        station.last_updated = station_update.timestamp
        models.db.session.add(station)


def _get_standby_or_productive(station):
    steps_in_progress = (
        models.db.session.query(models.MetrologyStep)
        .join(models.MetrologyStation)
        .filter(models.MetrologyStep.station == station)
        .filter(models.MetrologyStep.status_code == models.MetrologyTestStatusCode.in_progress.value)
        .all()
    )

    return (
        models.MetrologyStationStatusCode.productive.value
        if len(steps_in_progress)
        else models.MetrologyStationStatusCode.standby.value
    )


def move_to_next_step(current_step):
    now = sqlalchemy.sql.func.now()

    current_step_number = (
        models.db.session
        .query(models.metrology_request_step_association)
        .filter(models.metrology_request_step_association.c.metrology_step_id == current_step.id)
        .one()
    ).step_number

    next_step_assoc = (
        models.db.session
        .query(models.metrology_request_step_association)
        .filter_by(metrology_request_id=current_step.metrology_request.id, step_number=current_step_number+1)
        .one_or_none()
    )
    if next_step_assoc is not None:
        next_step = models.db.session.query(models.MetrologyStep).get(next_step_assoc.metrology_step_id)
        next_step.status_code = models.MetrologyTestStatusCode.ready.value
        next_step.move_in = now
        message = f"Moving test {current_step.metrology_request.name} to {next_step.station_name}"
        record_station_update_from_step(
            current_step.station,
            f"Moved Out MetrologyStep {current_step.id} in MetrologyRequest {current_step.metrology_request.id} "
            f"to {next_step.station_name}",
            now,
        )
        models.db.session.add(next_step)
    else:
        current_step.status_code = models.MetrologyTestStatusCode.moved_out.value
        current_step.metrology_request.status_code = models.MetrologyTestStatusCode.completed.value
        message = f"Request {current_step.metrology_request.name} is complete!"
        record_station_update_from_step(
            current_step.station,
            f"Moved Out MetrologyStep {current_step.id}, which completes "
            f"MetrologyRequest {current_step.metrology_request.id}",
            now,
        )

    return message
