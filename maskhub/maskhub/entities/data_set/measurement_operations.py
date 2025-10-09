from flask import flash, render_template, request, url_for, has_request_context
from maskhub import models
from maskhub.core.htmx_toast import add_toast
from maskhub.counting import delete_cached
from maskhub.entities.data_set.queries import get_dataset_measurements_query
from maskhub.entities.data_set.utils import commit_and_clear_cache, flash_and_redirect
from sqlalchemy import delete, insert


def add_measurements_to_dataset(measurements: list[models.Measurement | int], dataset: models.DataSet, api=False):
    if measurements and all(isinstance(m, int) for m in measurements):
        measurements = models.Measurement.query.filter(models.Measurement.id.in_(list(set(measurements)))).all()

    current_dataset_measurements = [
        measurement.id for measurement in get_dataset_measurements_query(dataset.id, filter_by_study_meta_keys=False).all()
    ]

    insert_rows = [
        {
            "data_set_id": dataset.id,
            "measurement_id": measurement.id,
            "die_id": measurement.die_id,
        }
        for measurement in measurements
        if measurement.id not in current_dataset_measurements
    ]

    if not insert_rows:
        if not api:
            return flash_and_redirect("All measurements already exist in dataset.", dataset.id, "warning")

    insert_statement = insert(models.measurement_dataset_association).values(insert_rows)

    models.db.session.execute(insert_statement)
    commit_and_clear_cache(dataset)

    if not api:
        return flash_and_redirect(
            f"Added {len(insert_rows)} measurement(s) to"
            f'<a href="{url_for("frontend.dataset", dataset_id=dataset.id)}" target="_blank"> {dataset.name} (#{dataset.id}).</a>',  # noqa
            dataset.id,
            "success",
        )


def add_single_measurement_to_dataset(dataset_id: int):
    """Used for undo-remove"""
    measurement_id = int(request.args.get("measurement_id"))
    dataset = models.DataSet.query.get_or_404(dataset_id)
    measurement = models.Measurement.query.get_or_404(measurement_id)
    data = dict(
        data_set_id=dataset.id,
        measurement_id=measurement_id,
        die_id=measurement.die_id,
    )
    insert_statement = insert(models.measurement_dataset_association).values([data])
    models.db.session.execute(insert_statement)
    commit_and_clear_cache(dataset)
    return add_toast(
        render_template("data_set/measurement.html", parent=dataset, obj=measurement),
        f"Undid removal of measurement {measurement_id}",
    )


def filter_measurements_for_dataset(dataset: models.DataSet, measurement_ids: set):
    query = (
        delete(models.measurement_dataset_association)
        .where(models.measurement_dataset_association.c.data_set_id == dataset.id)
        .where(~models.measurement_dataset_association.c.measurement_id.in_(measurement_ids))
    )

    models.db.session.execute(query)
    commit_and_clear_cache(dataset)

    flash(f"Filtered down to {len(measurement_ids)} measurements in the dataset")


def mark_measurement_as_bad(dataset_id: int):
    measurement_id = int(request.args.get("measurement_id"))
    dataset = models.DataSet.query.get_or_404(dataset_id)

    measurement = models.Measurement.query.filter(models.Measurement.id == measurement_id).one_or_none()

    measurement.is_bad = True

    models.db.session.add(measurement)
    models.db.session.commit()
    delete_cached(models.Run, measurement.run_id, None)

    commit_and_clear_cache(dataset)
    return flash_and_redirect(f"Marked measurement #{measurement_id} as bad", dataset.id, "success")


def mark_measurement_as_good(dataset_id: int):
    measurement_id = int(request.args.get("measurement_id"))
    dataset = models.DataSet.query.get_or_404(dataset_id)

    measurement = models.Measurement.query.filter(models.Measurement.id == measurement_id).one_or_none()

    measurement.is_bad = False

    models.db.session.add(measurement)
    models.db.session.commit()
    delete_cached(models.Run, measurement.run_id, None)

    commit_and_clear_cache(dataset)
    return flash_and_redirect(f"Marked measurement #{measurement_id} as good", dataset.id, "success")


def mark_measurement_da1_as_bad(dataset_id: int):
    measurement_id = int(request.args.get("measurement_id"))
    dataset = models.DataSet.query.get_or_404(dataset_id)

    measurement = models.Measurement.query.filter(models.Measurement.id == measurement_id).one_or_none()
    measurement.has_bad_da1 = True
    models.db.session.add(measurement)

    analysis = models.Analysis.query.filter(models.Analysis.measurement_id == measurement_id).all()
    if analysis:
        for a in analysis:
            a.is_bad = True
            models.db.session.add(a)

    models.db.session.commit()
    delete_cached(models.Run, measurement.run_id, None)

    commit_and_clear_cache(dataset)
    return flash_and_redirect(f"Marked da1 on measurement #{measurement_id} as bad", dataset.id, "success")


def mark_measurement_da1_as_good(dataset_id: int):
    measurement_id = int(request.args.get("measurement_id"))
    dataset = models.DataSet.query.get_or_404(dataset_id)

    measurement = models.Measurement.query.filter(models.Measurement.id == measurement_id).one_or_none()
    measurement.has_bad_da1 = False
    models.db.session.add(measurement)
    models.db.session.commit()
    delete_cached(models.Run, measurement.run_id, None)

    analysis = models.Analysis.query.filter(models.Analysis.measurement_id == measurement_id).all()
    if analysis:
        for a in analysis:
            a.is_bad = False
            models.db.session.add(a)

    commit_and_clear_cache(dataset)
    return flash_and_redirect(f"Marked da1 on measurement #{measurement_id} as good", dataset.id, "success")


def remove_measurements_from_dataset(dataset: models.DataSet, measurement_ids: set):
    query = (
        delete(models.measurement_dataset_association)
        .where(models.measurement_dataset_association.c.data_set_id == dataset.id)
        .where(models.measurement_dataset_association.c.measurement_id.in_(measurement_ids))
    )

    models.db.session.execute(query)
    commit_and_clear_cache(dataset)

    if has_request_context() and request.referrer:
        flash(f"Removed {len(measurement_ids)} measurements from the dataset")


def remove_single_measurement_from_dataset(dataset_id: int):
    measurement_id = int(request.args.get("measurement_id"))
    dataset = models.DataSet.query.get_or_404(dataset_id)

    query = (
        delete(models.measurement_dataset_association)
        .where(models.measurement_dataset_association.c.data_set_id == dataset.id)
        .where(models.measurement_dataset_association.c.measurement_id.in_([measurement_id]))
    )

    models.db.session.execute(query)
    commit_and_clear_cache(dataset)

    return add_toast(
        render_template(
            "data_set/measurement_removed.html",
            obj=dataset,
            measurement_id=measurement_id,
        ),
        f"Removed measurement #{measurement_id} from dataset",
    )
