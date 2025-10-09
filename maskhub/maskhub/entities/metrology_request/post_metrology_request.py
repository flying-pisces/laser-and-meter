import datetime
from itertools import chain
import json
import traceback

from flask import flash, request
from sqlalchemy import insert, update

from maskhub import counting, models
from maskhub.entities.metrology_request.forms import MetrologyRequestForm
from maskhub.entities.metrology_request.api_validation import AttrJson, EndpointValidationError
from maskhub.entities.metrology_request.metrology_data import trigger_measurement_data_parsing
from maskhub.entities.metrology_request.types import MaterialSizes
from maskhub.entities.metrology_request.utils import (
    first_step_in_request,
    get_or_create_metrology_request,
)
from maskhub.core.auth.startup import get_current_user


class EndpointProcessingError(Exception):
    pass


def create_metrology_request_with_steps():
    if "JSON" in request.form:
        form_data = _validate_endpoint_form()
        form = MetrologyRequestForm(formdata=None, obj=form_data)
    else:
        form = MetrologyRequestForm(formdata=request.form)

    wafer_ids = [
        wafer_id.strip().upper()
        for wafer_id in form.data['wafer_ids'].split(',')
        if len(wafer_id)
    ]
    chip_ids = [
        int(chip)
        for chip in form.data['chip_ids'].split(',')
        if chip is not None and len(chip)
    ] or [None]

    all_metrology_requests = []
    for wafer_id in wafer_ids:
        for chip_id in chip_ids:
            metrology_request = _create_or_update_metrology_request(form, wafer_id, chip_id)
            if metrology_request is not None:
                _get_or_create_metrology_steps(form, metrology_request)
                all_metrology_requests.append(metrology_request)

    _set_metrology_request_statuses(all_metrology_requests)
    models.db.session.commit()


def _create_or_update_metrology_request(form, wafer_id, chip_id):
    try:
        metrology_request = _populate_metrology_request(wafer_id, chip_id, form)
        if metrology_request.id is None or form.data.get('update_existing_metrology_requests', False):
            models.db.session.add(metrology_request)
            models.db.session.flush()
            counting.delete_cached(models.MetrologyRequest, metrology_request.id, None)

        return metrology_request

    except Exception as e:
        models.db.session.rollback()
        if request.referrer:
            flash(
                f"Error creating MetrologyRequest with name {form.data['request_name']}, "
                f"wafer ID {wafer_id}, chip {chip_id}. Error: {e}",
                category="danger"
            )
        else:
            raise EndpointProcessingError([f'Error: {e}. {traceback.format_exc()}'])

    return None


def _get_or_create_metrology_steps(form, metrology_request):
    try:
        allow_step_updates = form.data.get('update_existing_metrology_steps', False)
        allow_data_updates = form.data.get('update_existing_metrology_data', False)
        all_metrology_data = []

        existing_steps, new_steps = _get_existing_and_new_metrology_steps(form, metrology_request)

        for existing_step, new_step in zip(existing_steps, new_steps):
            _populate_metrology_step(metrology_request, existing_step, new_step, allow_step_updates)
            new_metrology_data = _create_or_update_metrology_data(new_step, existing_step, allow_data_updates)
            all_metrology_data.extend(new_metrology_data)

        _update_metrology_association(metrology_request.id, existing_steps)

        models.db.session.flush()

        for existing_step in existing_steps:
            counting.delete_cached(models.MetrologyStep, existing_step.id, None)

        for metrology_data in all_metrology_data:
            trigger_measurement_data_parsing(metrology_data)
            counting.delete_cached(models.MetrologyData, metrology_data.id, None)

        if request.referrer:
            flash(
                f"Successfully created MetrologyRequest with name {metrology_request.request_name}; "
                f"wafer ID: {metrology_request.wafer_name}; chip {metrology_request.chip}; "
                f"stations: {', '.join(map(lambda step: step.station_name, existing_steps))}"
            )

    except Exception as e:
        models.db.session.rollback()
        if request.referrer:
            flash(
                f"Error creating MetrologyStep for "
                f"wafer ID {metrology_request.wafer_name}; chip {metrology_request.chip}; "
                f"stations: {', '.join(map(lambda step: step.station_name, existing_steps))}; "
                f"Error: {e}",
                category="danger"
            )
        else:
            raise EndpointProcessingError([f'Error: {e}. {traceback.format_exc()}'])


def _create_or_update_metrology_data(row, metrology_step, allow_data_updates):
    all_metrology_data = []

    filenames = [
        filename.strip()
        for filename in row.get("filenames", "").split(",")
        if len(filename.strip())
    ]
    for filename in filenames:
        s3_file = f"{metrology_step.station_name.strip()}/{filename}"
        metrology_data = _get_or_create_metrology_data(s3_file)
        if metrology_data.id is None or allow_data_updates:
            metrology_data.metrology_step_id = metrology_step.id
            models.db.session.add(metrology_data)
            models.db.session.flush()

        all_metrology_data.append(metrology_data)

    return all_metrology_data


def _populate_metrology_request(wafer_id, chip_id, form):
    project_id = int(form.data.get('project_id')) if len(form.data.get('project_id')) else None
    allow_request_updates = form.data.get('update_existing_metrology_requests', False)
    requested_completion_date = _get_requested_completion_date(form.data.get('requested_completion_date'))

    metrology_request = get_or_create_metrology_request(wafer_id, chip_id)
    if metrology_request.id is None or allow_request_updates:
        metrology_request.request_name = form.data['request_name']
        metrology_request.requester_id = get_current_user().id
        metrology_request.priority = int(form.data['priority'])
        metrology_request.wafer_name = wafer_id
        metrology_request.chip = chip_id
        metrology_request.status_code = form.data['status_code']
        metrology_request.process_type = form.data['process_type']
        metrology_request.material_size = MaterialSizes(form.data['material_size']).value
        metrology_request.program = form.data['program']
        metrology_request.project_id = project_id
        metrology_request.requested_completion_date = requested_completion_date
        metrology_request.is_bad = form.data.get('is_bad', False)

    return metrology_request


def _get_timestamp(row):
    row_filenames = row.get('filenames')
    if isinstance(row_filenames, str) and len(row_filenames):
        return datetime.datetime.utcnow()

    return None


def _populate_metrology_step(metrology_request, existing_step, new_step, allow_step_updates):
    if not (existing_step.id is None or allow_step_updates):
        return

    timestamp = _get_timestamp(new_step)
    status_code = models.MetrologyTestStatusCode.waiting_for_previous_test.value \
        if timestamp is not None \
        else models.MetrologyTestStatusCode.moved_out.value

    existing_station_changed = existing_step.id is not None and existing_step.station_name != new_step['station_name']
    if existing_station_changed:
        _unlink_metrology_data(existing_step.id)

    existing_step.station_name = new_step["station_name"]
    existing_step.recipe = new_step.get("recipe", "")
    existing_step.instruction = new_step.get("instruction", "")
    existing_step.move_in = timestamp
    existing_step.start = timestamp
    existing_step.stop = timestamp
    existing_step.move_out = timestamp
    existing_step.status_code = new_step.get("status_code", status_code)
    existing_step.metrology_request_id = metrology_request.id
    existing_step.additional_fields = new_step.get("additional_fields", {})

    if timestamp is not None:
        existing_step.status_code = models.MetrologyTestStatusCode.moved_out.value

    models.db.session.add(existing_step)
    models.db.session.flush()


def ordered_metrology_steps(metrology_request_id: int):
    return (
        models.db.session
        .query(models.MetrologyStep)
        .join(models.metrology_request_step_association)
        .filter(models.metrology_request_step_association.c.metrology_request_id == metrology_request_id)
        .order_by(models.metrology_request_step_association.c.step_number)
        .all()
    )


def _get_or_create_metrology_data(filename):
    return (
        models.MetrologyData.query
        .filter(models.MetrologyData.filename == filename)
        .one_or_none()
    ) or models.MetrologyData(filename=filename)


def _set_metrology_request_statuses(all_metrology_requests):
    for metrology_request in all_metrology_requests:
        _set_request_to_ready(metrology_request)


def _set_request_to_ready(metrology_request):
    status = models.MetrologyTestStatusCode.ready.value
    first_step = first_step_in_request(metrology_request.id)

    metrology_request.status_code = status
    if first_step is not None:
        first_step.status_code = status


def _get_requested_completion_date(form_requested_completion_date):
    if isinstance(form_requested_completion_date, str) and form_requested_completion_date.strip():
        return datetime.datetime.fromisoformat(form_requested_completion_date)
    elif isinstance(form_requested_completion_date, (datetime.date, datetime.datetime)):
        return form_requested_completion_date
    else:
        return None


def _validate_endpoint_form():
    json_loads = json.loads(request.form.get("JSON").replace("'", '"'))
    json_as_class_attrs = AttrJson(**json_loads)
    errors = json_as_class_attrs.compute_validation_errors()

    if len(errors):
        raise EndpointValidationError(errors)

    return json_as_class_attrs


def _unlink_metrology_data(metrology_step_id):
    query = models.MetrologyData.query.filter_by(metrology_step_id=metrology_step_id)
    metro_data_ids = list(chain(*query.with_entities(models.MetrologyData.id).all()))
    query.delete()

    models.db.session.commit()

    for metro_data_id in metro_data_ids:
        counting.delete_cached(models.MetrologyData, metro_data_id, None)


def _get_existing_and_new_metrology_steps(form, metrology_request):
    existing_steps = ordered_metrology_steps(metrology_request.id)
    new_steps = form.data.get("steps", [])
    len_existing, len_new = len(existing_steps), len(new_steps)
    if len_existing > len_new:
        for step in existing_steps[len_new:]:
            models.db.session.delete(step)
            counting.delete_cached(models.MetrologyStep, step.id, None)
        models.db.session.flush()
    elif len_existing < len_new:
        # Note: `existing_steps.extend([models.MetrologyStep()] * (len_new - len_existing))` doesn't work because
        #       of https://github.com/satwikkansal/wtfpython?tab=readme-ov-file#-deep-down-were-all-the-same
        for _ in range(len_new - len_existing):
            existing_steps.append(models.MetrologyStep())
    return existing_steps, new_steps


def _update_metrology_association(metrology_request_id, ordered_metrology_steps):
    for idx, step in enumerate(ordered_metrology_steps):
        _update_or_create_table_association(metrology_request_id, step.id, idx)


def _update_or_create_table_association(metrology_request_id, metrology_step_id, step_number):
    assoc_entry = (
        models.db.session
        .query(models.metrology_request_step_association)
        .filter_by(metrology_step_id=metrology_step_id)
        .one_or_none()
    )

    if assoc_entry is None:
        insert_statement = (
            insert(models.metrology_request_step_association)
            .values(
                metrology_request_id=metrology_request_id,
                metrology_step_id=metrology_step_id,
                step_number=step_number
            )
        )
        models.db.session.execute(insert_statement)
        return

    if assoc_entry.step_number != step_number:
        update_statement = (
            update(models.metrology_request_step_association)
            .where(models.metrology_request_step_association.c.metrology_step_id == metrology_step_id)
            .values(step_number=step_number)
        )
        models.db.session.execute(update_statement)
