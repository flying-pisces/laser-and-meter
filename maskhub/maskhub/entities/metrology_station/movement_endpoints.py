import sqlalchemy.sql
from flask import request, flash
from werkzeug.utils import redirect

from maskhub import models
from maskhub.entities.metrology_station.status import move_to_next_step, record_station_update_from_step


def move_in_test():
    try:
        step_id = request.args.get("step_id")
        step = models.db.session.query(models.MetrologyStep).get(step_id)
        notes = request.form.get("notes")
        now = sqlalchemy.sql.func.now()

        step.move_in = now
        step.metrology_request.updated = now
        step.notes = notes
        models.db.session.flush()

        record_station_update_from_step(
            step.station,
            f"Moved In MetrologyStep {step.id} in MetrologyRequest {step.metrology_request.id}",
            now,
        )

        models.db.session.commit()
        flash(f"Moving in test for {step.metrology_request.name}")
    except Exception as e:
        flash(str(e), category="danger")

    if request.referrer:
        return redirect(request.referrer)

    return ""


def start_test():
    try:
        step_id = request.args.get("step_id")
        step = models.db.session.query(models.MetrologyStep).get(step_id)
        now = sqlalchemy.sql.func.now()
        notes = request.form.get("notes")

        step.start = now
        step.metrology_request.updated = now
        step.status_code = models.MetrologyTestStatusCode.in_progress.value
        step.notes = notes
        step.metrology_request.status_code = (
            models.MetrologyTestStatusCode.in_progress.value
        )
        models.db.session.flush()

        record_station_update_from_step(
            step.station,
            f"Started MetrologyStep {step.id} in MetrologyRequest {step.metrology_request.id}",
            now,
        )

        models.db.session.commit()
        flash(f"Starting test for {step.metrology_request.name}")
    except Exception as e:
        flash(str(e), category="danger")

    if request.referrer:
        return redirect(request.referrer)

    return ""


def finish_test():
    try:
        step_id = request.args.get("step_id")
        step = models.db.session.query(models.MetrologyStep).get(step_id)
        now = sqlalchemy.sql.func.now()
        notes = request.form.get("notes")

        step.stop = now
        step.metrology_request.updated = now
        step.status_code = models.MetrologyTestStatusCode.completed.value
        step.notes = notes
        record_station_update_from_step(
            step.station,
            f"Finished MetrologyStep {step.id} in MetrologyRequest {step.metrology_request.id}",
            now,
        )

        models.db.session.commit()
        flash(f"Finishing test for {step.metrology_request.name}")
    except Exception as e:
        flash(str(e), category="danger")

    if request.referrer:
        return redirect(request.referrer)

    return ""


def reset_test():
    try:
        step_id = request.args.get("step_id")
        step = models.db.session.query(models.MetrologyStep).get(step_id)
        notes = request.form.get("notes")

        step.start = None
        step.stop = None
        step.metrology_request.updated = sqlalchemy.sql.func.now()
        step.status_code = models.MetrologyTestStatusCode.ready.value
        step.notes = notes
        record_station_update_from_step(
            step.station,
            f"Reset MetrologyStep {step.id} in MetrologyRequest {step.metrology_request.id}",
        )

        models.db.session.commit()
        flash(f"Resetting test {step.metrology_request.name} to {step.status_code}")
    except Exception as e:
        flash(str(e), category="danger")

    if request.referrer:
        return redirect(request.referrer)

    return ""


def move_out_test():
    try:
        step_id = request.args.get("step_id")
        step = models.db.session.query(models.MetrologyStep).get(step_id)
        now = sqlalchemy.sql.func.now()
        notes = request.form.get("notes")

        step.metrology_request.updated = now
        step.status_code = models.MetrologyTestStatusCode.moved_out.value
        step.notes = notes
        step.move_out = now
        message = move_to_next_step(step)
        models.db.session.commit()

        flash(message)
    except Exception as e:
        flash(str(e), category="danger")

    if request.referrer:
        return redirect(request.referrer)

    return ""


def save_notes():
    try:
        step_id = request.args.get("step_id")
        step = models.db.session.query(models.MetrologyStep).get(step_id)
        notes = request.form.get("notes")

        step.notes = notes
        models.db.session.commit()
        flash(f"Saving notes for {step.metrology_request.name}")
    except Exception as e:
        flash(str(e), category="danger")

    if request.referrer:
        return redirect(request.referrer)

    return ""
