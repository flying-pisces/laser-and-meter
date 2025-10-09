from flask import flash, request
from markupsafe import Markup
import sqlalchemy

from maskhub import models
from maskhub.entities.metrology_station.status import move_to_next_step, record_station_update_from_step


_STATUSES = (
    models.MetrologyTestStatusCode.ready.value,
    models.MetrologyTestStatusCode.in_progress.value,
    models.MetrologyTestStatusCode.completed.value,
    # Show moved_out column to let operators move material out of station
    # but don't show any moved_out material by default because the material
    # is no longer at this station
    models.MetrologyTestStatusCode.moved_out.value,
)
ARROW_DOWN_THEN_RIGHT = '&#x21B3;'
STEP = "Step"
LEN_STEP = len(STEP)


def set_bulk_move(metrology_station_id):
    form_keys = [key for key in request.form]
    if form_keys:
        status_steps = _convert_form_to_steps(form_keys)
        _update_models(status_steps)
        _pop_moved_out(status_steps)
    else:
        station_name = models.MetrologyStation.query.get(metrology_station_id).name
        status_steps = _steps_per_status(station_name)

    return _build_markup(status_steps)


def _build_markup(status_steps):
    markup = '<div class="htmx-indicator">Updating...</div>'
    for status, metrology_steps in status_steps.items():
        markup += _div(_input(status), ' text-secondary border-secondary')
        markup += ''.join(
            _div(_input(step), class_attrs='text-primary border-primary px-4')
            for step in metrology_steps
        )
    return Markup(markup)


def _input(value):
    if isinstance(value, models.MetrologyStep):
        wafer_dash_chip = models.MetrologyRequest.query.get(value.metrology_request.id).name
        attrs = f'type="hidden" name="{STEP}{value.id}" value="{value.status_code}"'
        return f'<input {attrs} /> {ARROW_DOWN_THEN_RIGHT} {wafer_dash_chip}  (#{value.id})'
    else:
        attrs = f'type="hidden" name="{value}" value="{value}"'
        return f'<input {attrs} /> <h5>{value}</h5>'


def _div(inner_html, class_attrs='', style_attrs=''):
    _attrs = f'class="my-1 px-2 text-left border {class_attrs}" ' \
        'draggable="true" ondrag="this.style.cursor=\'grabbing\'"'
    return f'<div {_attrs} style="{style_attrs}">{inner_html}</div>'


def _steps_per_status(metrologystation_name):
    query_steps_matching_station = (
        models.db.session.query(models.MetrologyStep)
        .filter(models.MetrologyStep.station_name == metrologystation_name)
        .filter(models.MetrologyStep.status_code != models.MetrologyTestStatusCode.moved_out.value)
    )
    return {
        status: tuple(
            query_steps_matching_station
            .filter_by(status_code=status)
            .all()
        )
        for status in _STATUSES
    }


def _convert_form_to_steps(form_keys):
    out = {
        status: []
        for status in _STATUSES
    }

    current_status = models.MetrologyTestStatusCode.ready.value
    for key in form_keys:
        if key in _STATUSES:
            current_status = key
            continue

        out[current_status].append(
            models.MetrologyStep.query.get(key[LEN_STEP:])
        )

    return out


def _update_step_timestamps(step, status):
    step.move_in = step.move_in or sqlalchemy.sql.func.now()
    if status == models.MetrologyTestStatusCode.ready.value:
        step.start = step.stop = step.move_out = None
        return

    step.start = step.start or sqlalchemy.sql.func.now()
    if status == models.MetrologyTestStatusCode.in_progress.value:
        step.stop = step.move_out = None
        return

    step.stop = step.stop or sqlalchemy.sql.func.now()
    if status == models.MetrologyTestStatusCode.completed.value:
        step.move_out = None
        return

    step.move_out = step.move_out or sqlalchemy.sql.func.now()


def _update_models(status_steps):
    for status, steps in status_steps.items():
        for step in steps:
            step.status_code = status
            _update_step_timestamps(step, status)
            models.db.session.add(step)
            record_station_update_from_step(
                step.station,
                f"Moved In MetrologyStep {step.id} in MetrologyRequest {step.metrology_request.id}",
                sqlalchemy.sql.func.now(),
            )
    models.db.session.commit()


def _pop_moved_out(status_steps):
    for step in status_steps[models.MetrologyTestStatusCode.moved_out.value]:
        message = move_to_next_step(step)
        models.db.session.add(step)
        flash(message)
    models.db.session.commit()

    status_steps[models.MetrologyTestStatusCode.moved_out.value].clear()
