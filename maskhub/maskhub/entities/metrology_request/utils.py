import datetime

import pytz
from sqlalchemy import insert, select, update

from maskhub import models
from maskhub.core.auth.startup import get_current_user


LEN_WAFER_NAME_WITHOUT_CHECKSUM = 10


def create_metrology_step(metrology_request_id, **kwargs):
    metrology_step = models.MetrologyStep(**kwargs)
    models.db.session.add(metrology_step)
    models.db.session.flush()

    _create_association_for_step(metrology_request_id, metrology_step)
    models.db.session.commit()
    return metrology_step


def _create_association_for_step(metrology_request_id, metrology_step):
    num_steps = (
        models.db.session
        .query(models.metrology_request_step_association)
        .filter_by(metrology_request_id=metrology_request_id)
        .count()
    )

    ins = insert(models.metrology_request_step_association).values({
        "metrology_request_id": metrology_request_id,
        "metrology_step_id": metrology_step.id,
        "step_number": num_steps,
    })
    models.db.session.execute(ins)


def delete_metrology_step(metrology_step_id):
    current_step_number = (
        models.db.session
        .query(models.metrology_request_step_association)
        .filter_by(metrology_step_id=metrology_step_id)
        .one()
    ).step_number

    models.db.session.delete(models.db.session.query(models.MetrologyStep).get(metrology_step_id))
    models.db.session.commit()

    update_steps_after_current = (
        update(models.metrology_request_step_association)
        .where(models.metrology_request_step_association.c.step_number > current_step_number)
        .values(step_number=models.metrology_request_step_association.c.step_number - 1)
    )
    models.db.session.execute(update_steps_after_current)
    models.db.session.commit()


def create_metrology_request(wafer_name, **kwargs):
    user = get_current_user() or models.MaskhubUser.query.first()
    kwargs = {
        "status_code": models.MetrologyTestStatusCode.ready.value,
        "requester_id": user.id,
        "wafer_name": wafer_name,
        **kwargs
    }
    metrology_request = models.MetrologyRequest(**kwargs)

    models.db.session.add(metrology_request)
    models.db.session.commit()

    return metrology_request


def convert_local_to_utc(timestamp: datetime.datetime, timezone: str):
    local = pytz.timezone(timezone)
    local_dt = local.localize(timestamp, is_dst=None)
    return local_dt.astimezone(pytz.utc)


def first_step_in_request(metrology_request_id):
    first_step_query = (
        select(models.metrology_request_step_association.c.metrology_step_id)
        .where(models.metrology_request_step_association.c.metrology_request_id == metrology_request_id)
        .order_by(models.metrology_request_step_association.c.step_number.asc())
    )
    step_id = models.db.session.execute(first_step_query).first()

    return models.MetrologyStep.query.get(step_id)


def last_step_in_request(metrology_request_id):
    last_step_query = (
        select(models.metrology_request_step_association.c.metrology_step_id)
        .where(models.metrology_request_step_association.c.metrology_request_id == metrology_request_id)
        .order_by(models.metrology_request_step_association.c.step_number.desc())
    )
    step_id = models.db.session.execute(last_step_query).first()

    return models.MetrologyStep.query.get(step_id)


def create_metrology_data(**kwargs):
    metrology_data = models.MetrologyData(**kwargs)
    models.db.session.add(metrology_data)
    models.db.session.commit()

    return metrology_data


def get_metrology_request(wafer_name, chip_id):
    return (
        models.MetrologyRequest.query
        .filter(models.MetrologyRequest.wafer_name.startswith(wafer_name_without_checksum(wafer_name)))
        .filter(models.MetrologyRequest.chip == chip_id)
        .one_or_none()
    )


def get_or_create_metrology_request(wafer_id, chip_id):
    existing_request = get_metrology_request(wafer_id, chip_id)
    if existing_request:
        return existing_request

    return models.MetrologyRequest(wafer_name=wafer_id, chip=chip_id)


def wafer_name_without_checksum(wafer_name):
    return wafer_name[:LEN_WAFER_NAME_WITHOUT_CHECKSUM]


def get_test_status_code_choices():
    return [(status, status) for status in models.MetrologyTestStatusCode.values()]


def get_all_stations():
    stations = (
        models.db.session.query(models.MetrologyStation.name)
        .with_entities(models.MetrologyStation.name)
        .order_by(models.MetrologyStation.name)
        .all()
    )
    return [station.name for station in stations]


def get_all_station_choices():
    return [(station, station) for station in get_all_stations()]
