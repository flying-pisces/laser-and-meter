import datetime
import re
import requests

from flask import current_app
from maskhub import counting, models
from maskhub.entities.metrology_request.forms import ProcessTypes
from maskhub.lambdas import get_lambda_context
from maskhub.lambdas.scheduled import send_mail_and_return_error_code
from maskhub.entities.metrology_request.s3 import recently_updated_s3_files, s3_files_matching_station
from maskhub.entities.metrology_request.utils import create_metrology_step, get_metrology_request


_WAFER_CHIP_MATCH = re.compile(r"([A-Za-z0-9]{10,12})(?:-(\d{3}))?")
r"""
Matches 10 or 12 alphanumeric characters (but notably not underscore so \w can't be used) that represent the wafer ID
followed by an optional hyphen and 3-digit number that represents the chip number.

The match returns a 2-tuple (wafer_id, chip), where wafer_id is the 10- or 12-digit wafer ID; and chip is either a
3-digit string that's castable to an int respresenting a chip, or an empty string when a chip match doesn't occur.
"""
_PROCESS_MATCH = re.compile(r"[^A-Za-z0-9](BTO|STO)[^A-Za-z0-9]")
"""
Matches one of the 3-character process types when the characters before and after are not uppercase letters.
"""


def lambda_handler(event, context):
    """
    Triggers event to that creates MetrologyData for uploaded metrology files and associates it to the MetrologyRequest
    by wafer ID, which is a column in MetrologyRequest, and station name, which is a column in a linked MetrologyStep
    """
    with get_lambda_context():
        try:
            stations = models.MetrologyStation.query.all()
            _link_new_s3_files(stations)
            _link_updated_s3_files(stations)
            models.db.session.commit()
            return {"statusCode": 200}

        except Exception:
            models.db.session.rollback()
            return send_mail_and_return_error_code(job_name="auto-link-metrology-data")

        finally:
            models.db.session.close()


def _link_new_s3_files(stations):
    unlinked_files_per_station = _get_unlinked_files_per_station(stations)

    for station_name, file_names in unlinked_files_per_station.items():
        for file_name in file_names:
            metrology_request = _get_metrology_request_from_file(file_name)
            if metrology_request is None:
                continue

            metrology_step = _get_or_create_metrology_step(station_name, metrology_request)

            models.db.session.commit()
            counting.delete_cached(models.MetrologyRequest, metrology_request.id, None)
            counting.delete_cached(models.MetrologyStep, metrology_step.id, None)

            _trigger_metrology_data_parsing(file_name, metrology_step.id)


def _link_updated_s3_files(stations):
    updated_s3_files = recently_updated_s3_files(stations)
    mh_files = _get_maskhub_files_with_utc_timestamp_per_station(stations, updated_s3_files)

    for station_name, file_names in mh_files.items():
        for file_name in file_names:
            metrology_request = _get_metrology_request_from_file(file_name)
            if metrology_request is None:
                continue

            metrology_step = _get_or_create_metrology_step(
                station_name, metrology_request
            )
            _trigger_metrology_data_parsing(file_name, metrology_step.id)


def _get_maskhub_files_per_station(stations):
    return {
        station: set(*zip(
            *models.db.session
            .query(models.MetrologyData, models.MetrologyStep)
            .filter(models.MetrologyStep.station == station)
            .filter(models.MetrologyData.metrology_step_id == models.MetrologyStep.id)
            .with_entities(models.MetrologyData.filename)
            .all()
        ))
        for station in stations
    }


def _get_maskhub_files_with_utc_timestamp_per_station(stations, recently_updated_s3_files):
    return {
        station.name: _get_outdated_files_per_station(station, recently_updated_s3_files[station])
        for station in stations
    }


def _get_outdated_files_per_station(station, recently_updated_s3_files):
    query = (
        models.db.session.query(models.MetrologyData, models.MetrologyStep)
        .filter(models.MetrologyStep.station == station)
        .with_entities(models.MetrologyData.filename, models.MetrologyData.timestamp)
    )
    s3_files = {
        s3_entry["Key"]: s3_entry["LastModified"]
        for s3_entry in recently_updated_s3_files
    }

    return list(
        filename
        for filename, timestamp in query
        if filename in s3_files and s3_files[filename] > timestamp.replace(tzinfo=datetime.timezone.utc)
    )


def _extract_wafer_id_and_chip(file_name):
    for match in _WAFER_CHIP_MATCH.findall(file_name):
        wafer, chip = match
        yield wafer, int(chip) if len(chip) else None


def _get_process_type(file_name):
    for match in _PROCESS_MATCH.findall(file_name):
        return match

    return None


def _get_unlinked_files_per_station(stations):
    maskhub_files_matching_station = _get_maskhub_files_per_station(stations)
    return {
        station.name:
            _s3_files_matching_station(station.name).difference(maskhub_files_matching_station[station])
        for station in stations
    }


def _s3_files_matching_station(station_name):
    return set(
        file_name
        for file_name in s3_files_matching_station(station_name)
        if file_name[-1] != '/'
    )


def _update_process_type(metrology_request, process_type):
    current_process_type = metrology_request.process_type
    if current_process_type == ProcessTypes.BTO.value:
        return

    if process_type in {ProcessTypes.BTO.value, ProcessTypes.STO.value}:
        metrology_request.process_type = process_type
        models.db.session.add(metrology_request)
        models.db.session.flush()

    return


def _make_wafer_id_12_characters_long(metrology_request, wafer_name):
    if len(metrology_request.wafer_name) < len(wafer_name):
        metrology_request.wafer_name = wafer_name
        models.db.session.add(metrology_request)
        models.db.session.flush()

    return metrology_request


def _get_metrology_request(wafer_name, chip, process_type):
    metrology_request = get_metrology_request(wafer_name, chip)

    if metrology_request is None:
        return metrology_request

    _update_process_type(metrology_request, process_type)
    return _make_wafer_id_12_characters_long(metrology_request, wafer_name)


def _get_metrology_request_from_file(file_name):
    process_type = _get_process_type(file_name)

    for wafer, chip in _extract_wafer_id_and_chip(file_name):
        metrology_request = _get_metrology_request(wafer, chip, process_type)
        if metrology_request is not None:
            return metrology_request

    return None


def _create_metrology_step(station_name, metrology_request):
    now = datetime.datetime.now(datetime.UTC)
    metrology_step_args = {
        "recipe": "",
        "instruction": "",
        "move_in": now,
        "start": now,
        "stop": now,
        "move_out": now,
        "status_code": models.MetrologyTestStatusCode.moved_out.value,
        "station_name": station_name,
        "metrology_request_id": metrology_request.id
    }
    return create_metrology_step(**metrology_step_args)


def _get_or_create_metrology_step(station_name, metrology_request):
    metrology_step = (
        models.MetrologyStep.query
        .filter(models.MetrologyStep.metrology_request == metrology_request)
        .filter(models.MetrologyStep.station_name == station_name)
        .one_or_none()
    )
    return metrology_step or _create_metrology_step(station_name, metrology_request)


def _trigger_metrology_data_parsing(filename: str, metrology_step_id: int):
    requests_url = f"{current_app.config.get('API_URL')}/metrologydata/"
    data = {"filename": filename, "metrology_step_id": metrology_step_id}
    response = requests.post(
        requests_url,
        data=data,
        headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
    )

    return response
