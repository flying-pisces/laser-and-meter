from flask import flash, request, redirect, url_for
from maskhub import models
from maskhub.entities.data_set.drilldown.forms import DieDataSetStatus
from maskhub.entities.data_set.drilldown.queries import get_drilldown_maaf_analyses
from sqlalchemy import select, update


def get_die_status(dataset_id: int, wafer_name: str, die_x: int, die_y: int):
    die = (
        models.Die.query.join(models.Wafer)
        .filter(models.Wafer.name == wafer_name)
        .filter(models.Die.x == die_x)
        .filter(models.Die.y == die_y)
        .with_entities(models.Die.id)
        .one_or_none()
    )

    query = (
        select(models.measurement_dataset_association.c.status)
        .where(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .where(models.measurement_dataset_association.c.die_id == die.id)
    )
    result = models.db.session.execute(query)
    status_list = [row[0] for row in result.fetchall()]

    if all(status_list):
        return str(status_list[0])
    else:
        return DieDataSetStatus.measured.value


def set_die_status():
    dataset_id = int(request.form.get("dataset_id"))
    die_x, die_y = [int(c) for c in request.form.get("coordinates").split(",")]
    wafer_name = request.form.get("wafer_name")
    status = request.form.get("status")

    die = (
        models.Die.query.join(models.Wafer)
        .filter(models.Wafer.name == wafer_name)
        .filter(models.Die.x == die_x)
        .filter(models.Die.y == die_y)
        .with_entities(models.Die.id)
        .one_or_none()
    )

    query = (
        update(models.measurement_dataset_association)
        .values(status=status)
        .where(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .where(models.measurement_dataset_association.c.die_id == die.id)
    )

    models.db.session.execute(query)
    models.db.session.commit()
    flash(f"Set die {die.id} status to {request.form.get('status')} for dataset {dataset_id}")
    if status == DieDataSetStatus.analysis_completed_por.value:
        analyses = get_drilldown_maaf_analyses(dataset_id, wafer_name, die_x, die_y)
        analyses_ids = [analysis.id for analysis in analyses]
        query = update(models.Analysis).values(is_por=True).where(models.Analysis.id.in_(analyses_ids))
        models.db.session.execute(query)
        models.db.session.commit()

    elif status == DieDataSetStatus.analysis_completed_non_por.value:
        analyses = get_drilldown_maaf_analyses(dataset_id, wafer_name, die_x, die_y)
        analyses_ids = [analysis.id for analysis in analyses]
        query = update(models.Analysis).values(is_por=False).where(models.Analysis.id.in_(analyses_ids))
        models.db.session.execute(query)
        models.db.session.commit()

    if request.referrer:
        return redirect(request.referrer)

    return redirect(url_for("frontend.dataset", dataset_id=dataset_id))


def set_bulk_die_status():
    die_ids = [int(i) for i in request.form.getlist("die_ids")]
    status = request.form.get("status")
    dataset_id = int(request.form.get("dataset_id"))

    dies = (
        models.Die.query.join(models.Wafer)
        .filter(models.Die.id.in_(die_ids))
        .with_entities(
            models.Die.x,
            models.Die.y,
            models.Wafer.name,
        )
        .distinct()
        .all()
    )
    wafer_names = [d.name for d in dies]
    die_xs = [d.x for d in dies]
    die_ys = [d.y for d in dies]

    query = (
        update(models.measurement_dataset_association)
        .values(status=status)
        .where(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .where(models.measurement_dataset_association.c.die_id.in_(die_ids))
    )

    models.db.session.execute(query)
    models.db.session.commit()
    flash(f"Successfully set die statuses to {request.form.get('status')} for the {len(die_ids)} selected dies.")

    if status == DieDataSetStatus.analysis_completed_por.value:
        analyses = get_drilldown_maaf_analyses([dataset_id], wafer_names, die_xs, die_ys, multi=True)
        analyses_ids = [analysis.id for analysis in analyses]
        query = update(models.Analysis).values(is_por=True).where(models.Analysis.id.in_(analyses_ids))
        models.db.session.execute(query)
        models.db.session.commit()

    elif status == DieDataSetStatus.analysis_completed_non_por.value:
        analyses = get_drilldown_maaf_analyses([dataset_id], wafer_names, die_xs, die_ys, multi=True)
        analyses_ids = [analysis.id for analysis in analyses]
        query = update(models.Analysis).values(is_por=False).where(models.Analysis.id.in_(analyses_ids))
        models.db.session.execute(query)
        models.db.session.commit()

    if request.referrer:
        return redirect(request.referrer)

    return redirect(url_for("frontend.dataset", dataset_id=dataset_id))
