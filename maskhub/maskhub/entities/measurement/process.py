import json
import pytz
from datetime import datetime
from flask import abort, request
from sqlalchemy import or_

# from sqlalchemy.exc import OperationalError
from sqlalchemy import func

from maskhub import jobs, models, heuristics
from maskhub.analysis_functions import trigger_automatic_analysis_function_job, MODEL_FUNCTION_MAPPING
from maskhub.analysis_functions.device import DEVICE_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER
from maskhub.analysis_functions.measurement import MEASUREMENT_TYPE_MAP, MEASUREMENT_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER
from maskhub.entities.data_set.drilldown.status import DieDataSetStatus
from maskhub.entities.data_set.measurement_operations import add_measurements_to_dataset
from maskhub.entities.measurement.hashing import measurement_hash
from maskhub.entities.measurement.save import save
from maskhub.entities.measurement.thumbnail import trigger_render_measurement_thumbnail
from maskhub.core.associations import get_object_ids_to_link, associate_references_to_dependent_model


MEASUREMENT_ASSOCIATIONS = [
    (models.Device, "device"),
    (models.Die, "die"),
    (models.Chip, "chip"),
    (models.OpticalPath, "optical_path"),
    (models.Subassembly, "subassembly"),
    (models.Box, "box"),
    (models.Measurement, "reference_measurement"),
]


def process_measurement_pipeline(measurement: models.Measurement, form=None, update=False) -> None:
    """
    This function hashes the measurement, checks for duplicates in the database, saves and stores the measurement,
    lets MES know a wafer has received a new measurement, triggers heuristics job, generates a thumbnail,
    and triggers analysis on the measurement.
    """
    measurement.idempotency_hash = measurement_hash(measurement)
    duplicate_measurement = _find_duplicate_measurement(measurement, update)
    if duplicate_measurement:
        models.db.session.rollback()
        abort(
            409, description={"error": "found duplicate measurement record in database", "duplicate_measurement_id": duplicate_measurement}
        )
    if not update:
        link_measurement_associations(measurement, form)
    _update_tester_start_and_end_times(measurement, form)
    save(measurement)

    # try:
    #    trigger_add_measurement_to_dataset_and_trigger_da2(measurement)
    # except OperationalError:
    #    pass
    heuristics.trigger_measurement_heuristics_job(measurement.id)
    trigger_render_measurement_thumbnail(measurement)

    _trigger_analysis(measurement)
    _populate_active_run_time(measurement.run_id)


def link_measurement_associations(obj, form=None):
    foreign_key_models = [models.Device, models.Subassembly, models.Die, models.OpticalPath]
    insert_rows = []
    for model, name in MEASUREMENT_ASSOCIATIONS:
        object_ids = get_object_ids_to_link(model, form or request.form, label=f"{name}_id")
        if len(object_ids) > 0:
            insert_rows.append({"reference_model": model, "reference_ids": object_ids})
            if model in foreign_key_models:
                setattr(obj, f"{name}_id", object_ids[0])
    models.db.session.add(obj)
    models.db.session.flush()
    associate_references_to_dependent_model(obj, insert_rows)


def _populate_active_run_time(run_id) -> None:
    run = models.Run.query.get(run_id)
    try:
        run_data = (
            models.Measurement.query.join(models.Run)
            .filter(models.Measurement.run_id == run_id)
            .with_entities(
                models.Measurement.run_id,
                (func.max(models.Measurement.end_time) - models.Run.timestamp).label("total_active_run_time"),
            )
            .group_by(models.Measurement.run_id, models.Run.timestamp)
            .all()
        )

        if not run_data:
            return

        if run_data[0][1]:
            run.total_active_run_time = run_data[0][1].total_seconds()
            models.db.session.add(run)

        if run.test_request_id:
            test_request = models.TestRequest.query.get(run.test_request_id)
            test_request.total_active_run_time = sum(run.total_active_run_time or 0 for run in test_request.runs)

            models.db.session.add(test_request)
        models.db.session.commit()

    except Exception:
        return


def _update_tester_start_and_end_times(measurement: models.Measurement, form={}):
    start_time = (form.get("start_time") if form else None) or measurement.test_meta.get("test_run", {}).get("start_time")

    if start_time:
        measurement.start_time = _extract_timestamp_as_utc(start_time)

    end_time = (form.get("end_time") if form else None) or measurement.test_meta.get("test_run", {}).get("timestamp")

    if end_time:
        measurement.end_time = _extract_timestamp_as_utc(end_time)


def _extract_timestamp_as_utc(timestamp: str) -> datetime:
    """If timezone cannot be inferred from timestamp, assumes PDT - else converts to UTC as needed."""
    try:
        date_time = datetime.fromisoformat(timestamp)
        if not date_time.tzinfo:
            la_tz = pytz.timezone("America/Los_Angeles")
            date_time = la_tz.localize(date_time)

        return date_time.astimezone(pytz.utc)
    except ValueError:
        return None


def _find_duplicate_measurement(measurement, update=False):
    """Allows one measurement of the same hash if its an update"""
    first_duplicate_measurement = (
        models.Measurement.query.filter(models.Measurement.idempotency_hash == measurement.idempotency_hash)
    ).first()

    return first_duplicate_measurement.id if first_duplicate_measurement and not update else None


def trigger_add_measurement_to_dataset_and_trigger_da2(measurement: models.Measurement):
    job_type = models.CloudJobType.storage.value

    message_body = dict(
        measurement_id=measurement.id,
        job_type=job_type,
        target_model=models.Measurement.model_name,
    )
    jobs.enqueue_or_trigger(
        add_measurement_to_dataset_and_trigger_da2,
        name=f"Add measurement to dataset and trigger DA2 for measurement #{measurement.id}",
        message_body=message_body,
    )


def add_measurement_to_dataset_and_trigger_da2(measurement_id: int, job_id=None):
    measurement = models.Measurement.query.get(measurement_id)
    jobs.set_progress(0, "Finding matching datasets.", job_id)
    datasets = _get_matching_datasets(measurement)
    jobs.set_progress(50, "Adding and triggering on matching datasets.", job_id)
    for dataset in datasets:
        add_measurements_to_dataset([measurement], dataset, api=True)
        da2_analysis = dataset.study_meta.get("da2_analysis", [])
        da2_analysis_parameters = dataset.study_meta.get("da2_analysis_parameters", [])
        if da2_analysis and da2_analysis_parameters and len(da2_analysis) == len(da2_analysis_parameters):
            for analysis, parameters in zip(da2_analysis, da2_analysis_parameters):
                parameters["dataset_id"] = dataset.id
                parameters["die_id"] = measurement.die_id
                trigger_automatic_analysis_function_job(models.Die.model_name, measurement.die_id, analysis, json.dumps(parameters))
    jobs.set_progress(100, "Done.", job_id)


def _get_matching_datasets(measurement: models.Measurement) -> list[models.DataSet]:
    device = measurement.device
    die = measurement.die
    if device is None or die is None:
        return []

    teststation = measurement.teststation
    measurement_type = measurement.type
    temperature_k = measurement.test_meta.get("test_run", {}).get("temperature_k")
    device_group_name = device.device_groups[0].name if device.device_groups else None
    mask_id = device.cell.mask.id
    run_id = measurement.run.id

    query = (
        models.DataSet.query.join(models.Study, models.DataSet.study_id == models.Study.id)
        .join(models.Mask, models.Study.mask_id == models.Mask.id)
        .outerjoin(models.measurement_dataset_association, models.DataSet.id == models.measurement_dataset_association.c.data_set_id)
        .filter(
            or_(
                models.measurement_dataset_association.c.status.is_(None),
                models.measurement_dataset_association.c.status.in_(
                    [
                        DieDataSetStatus.measured.value,
                        DieDataSetStatus.re_measured.value,
                    ]
                ),
            )
        )
        .filter(models.Mask.id == mask_id)
    )

    study_meta = models.DataSet.study_meta

    filters = []

    filters.append(or_(~study_meta.has_key("measurement_type_name"), study_meta["measurement_type_name"].astext.contains(measurement_type)))
    filters.append(or_(~study_meta.has_key("run_ids"), study_meta["run_ids"].astext.contains(run_id)))

    if teststation:
        filters.append(or_(~study_meta.has_key("stations"), study_meta["stations"].astext.contains(teststation.name)))
    if temperature_k is not None:
        filters.append(or_(~study_meta.has_key("temperatures"), study_meta["temperatures"].astext.contains(str(temperature_k))))

    filters.append(or_(~study_meta.has_key("device_group_name"), study_meta["device_group_name"].astext.contains(device_group_name)))

    criteria_keys = ["stations", "measurement_type_name", "temperatures", "device_group_name"]
    at_least_one_key_present = or_(*(study_meta.has_key(k) for k in criteria_keys))
    query = query.filter(at_least_one_key_present)

    for condition in filters:
        query = query.filter(condition)

    return query.distinct().all()


def _trigger_analysis(measurement):
    analyses = list(zip([], []))
    measurement_type = measurement.type

    if measurement_type in MEASUREMENT_TYPE_MAP:
        analyses = list(
            zip(
                MEASUREMENT_TYPE_MAP[measurement_type],
                [{}] * len(MEASUREMENT_TYPE_MAP[measurement_type]),
            )
        )

    if measurement.device:
        cell = measurement.device.cell
        cell_analyses = list(
            zip(
                cell.meta.get("measurement_analysis") or [],
                cell.meta.get("measurement_analysis_parameters") or [],
            )
        )

        if cell_analyses:
            analyses_dict = {name: idx for idx, (name, _) in enumerate(analyses)}
            overridden_names = set()

            for name, params in cell_analyses:
                if name not in overridden_names:
                    if name in analyses_dict:
                        idx = analyses_dict[name]
                        analyses[idx] = (name, params)
                    else:
                        analyses.append((name, params))
                    overridden_names.add(name)
                else:
                    analyses.append((name, params))

    for function_name, parameters in analyses:
        if (
            function_name in MODEL_FUNCTION_MAPPING[models.Device.model_name]
            and function_name not in DEVICE_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER
        ):
            parameters["device_id"] = measurement.device.id
            trigger_automatic_analysis_function_job(
                models.Device.model_name,
                measurement.device.id,
                function_name,
                json.dumps(parameters),
            )
        elif (
            function_name in MODEL_FUNCTION_MAPPING[models.Measurement.model_name]
            and function_name not in MEASUREMENT_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER
        ):
            parameters["measurement_id"] = measurement.id
            trigger_automatic_analysis_function_job(
                models.Measurement.model_name,
                measurement.id,
                function_name,
                json.dumps(parameters),
            )
