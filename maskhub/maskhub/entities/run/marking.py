from flask import flash, redirect, request, url_for
from maskhub import models
from maskhub.counting import delete_cached
from sqlalchemy import update


def run_mark_por(run_id: int):
    query = update(models.Measurement).values(is_por=True).where(models.Measurement.run_id == run_id)
    run = models.Run.query.get(run_id)
    run.is_por = True

    models.db.session.execute(query)
    models.db.session.add(run)
    models.db.session.commit()
    delete_cached(models.Run, run_id, None)
    if request.referrer:
        flash(f"Set all the measurements in the run #{run_id} as por.")
        return redirect(url_for("frontend.run", run_id=run_id))


def run_mark_bad(run_id: int):
    query = update(models.Measurement).values(is_bad=True).where(models.Measurement.run_id == run_id)
    run = models.Run.query.get(run_id)
    run.is_bad = True

    models.db.session.execute(query)
    models.db.session.add(run)
    models.db.session.commit()
    delete_cached(models.Run, run_id, None)

    if request.referrer:
        flash(f"Set all the measurements in the run #{run_id} as bad.")
        return redirect(url_for("frontend.run", run_id=run_id))


def run_unmark_flags(run_id: int):
    query = update(models.Measurement).values(is_por=False).where(models.Measurement.run_id == run_id)

    run = models.Run.query.get(run_id)
    run.is_por = False
    run.is_bad = False

    models.db.session.execute(query)
    models.db.session.commit()

    query = update(models.Measurement).values(is_bad=False).where(models.Measurement.run_id == run_id)

    models.db.session.execute(query)
    models.db.session.add(run)
    models.db.session.commit()
    delete_cached(models.Run, run_id, None)
    if request.referrer:
        flash(f"Set all measurements in the run #{run_id} as not bad and not por.")
        return redirect(url_for("frontend.run", run_id=run_id))
