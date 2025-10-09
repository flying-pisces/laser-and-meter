import pytest
from maskhub import models
from maskhub.entities.data_set.drilldown.forms import DieDataSetStatus
from maskhub.heuristics import trigger_run_heuristics_job
from flask import request, url_for
from sqlalchemy import select
from werkzeug.datastructures import MultiDict

from maskhub.entities.data_set.measurement_operations import mark_measurement_as_good


@pytest.fixture()
def dataset(aclient, measurement_1, measurement_2, measurement_3, run_1):
    aclient.post(url_for("frontend.dataset_create_from_run", run_id=run_1.id))
    return models.DataSet.query.one()


def test_validate_dataset_created_from_run(dataset):
    assert len(dataset.measurements) == 3


def test_mark_single_dataset_measurement_as_bad_then_good(aclient, dataset):
    measurement = models.Measurement.query.first()
    assert not measurement.is_bad

    aclient.post(
        url_for(
            "frontend.dataset_mark_measurement_as_bad",
            dataset_id=dataset.id,
            measurement_id=measurement.id,
        )
    )
    assert measurement.is_bad

    aclient.post(
        url_for(
            "frontend.dataset_mark_measurement_as_good",
            dataset_id=dataset.id,
            measurement_id=measurement.id,
        )
    )
    assert not measurement.is_bad


def test_mark_single_dataset_measurement_da1_as_bad_then_good(aclient, dataset):
    measurement = models.Measurement.query.first()
    assert not measurement.has_bad_da1

    aclient.post(
        url_for(
            "frontend.dataset_mark_measurement_da1_as_bad",
            dataset_id=dataset.id,
            measurement_id=measurement.id,
        )
    )
    assert measurement.has_bad_da1

    aclient.post(
        url_for(
            "frontend.dataset_mark_measurement_da1_as_good",
            dataset_id=dataset.id,
            measurement_id=measurement.id,
        )
    )
    assert not measurement.has_bad_da1


def test_mark_single_dataset_measurement_as_bad_and_clean(aclient, dataset):
    measurement = models.Measurement.query.first()
    assert not measurement.is_bad
    aclient.post(
        url_for(
            "frontend.dataset_mark_measurement_as_bad",
            dataset_id=dataset.id,
            measurement_id=measurement.id,
        )
    )
    assert measurement.is_bad

    num_dataset_original_measurements = len(dataset.measurements)
    assert (
        _clean_bad_measurements_and_get_measurement_count(aclient, dataset)
        == num_dataset_original_measurements - 1
    )


def test_mark_all_dataset_measurements_as_bad_and_clean(aclient, dataset):
    measurements = models.Measurement.query.all()
    for measurement in measurements:
        aclient.post(
            url_for(
                "frontend.dataset_mark_measurement_as_bad",
                dataset_id=dataset.id,
                measurement_id=measurement.id,
            )
        )

    assert _clean_bad_measurements_and_get_measurement_count(aclient, dataset) == 0


def test_clean_up_failed_measurements(
    aclient, mocker, dataset, run_1, always_fail_heuristic
):
    mocker.patch("maskhub.heuristics.requests", aclient)
    trigger_run_heuristics_job(run_1.id)

    aclient.post(
        url_for("frontend.dataset_overview_failed_measurements", dataset_id=dataset.id)
    )

    assert len(dataset.measurements) == 0


def test_remove_single_dataset_measurement(aclient, dataset):
    measurement = models.Measurement.query.first()
    aclient.post(
        url_for(
            "frontend.dataset_remove_measurement",
            dataset_id=dataset.id,
            measurement_id=measurement.id,
        )
    )
    assert len(dataset.measurements) == 2


@pytest.mark.parametrize(
    "status",
    [
        (DieDataSetStatus.measured.value),
        (DieDataSetStatus.re_measured.value),
        (DieDataSetStatus.raw_data_completed.value),
        (DieDataSetStatus.analysis_completed_non_por.value),
        (DieDataSetStatus.analysis_completed_por.value),
    ],
)
def test_set_die_status(aclient, dataset, status):
    dataset_die = [m.die for m in models.DataSet.query.get(dataset.id).measurements][0]
    dataset_die_coordinates = f"{dataset_die.x}, {dataset_die.y}"
    dataset_wafer_name = [
        m.die.wafer.name for m in models.DataSet.query.get(dataset.id).measurements
    ][0]

    form_data = MultiDict(
        {
            "dataset_id": dataset.id,
            "coordinates": dataset_die_coordinates,
            "wafer_name": dataset_wafer_name,
            "status": status,
        }
    )

    response = aclient.post(url_for("frontend.dataset_drilldown_set_die_status"), data=form_data)
    assert response.status_code == 302

    query = (
        select(models.measurement_dataset_association.c.status)
        .where(models.measurement_dataset_association.c.data_set_id == dataset.id)
        .where(models.measurement_dataset_association.c.die_id == dataset_die.id)
    )
    result = models.db.session.execute(query)
    assert result.fetchall()[0][0] == status


@pytest.mark.parametrize(
    "obj_id, model_name, endpoint, total_measurements",
    [
        ("1", "die", "dataset_remove_object", 2),
        ("2", "die", "dataset_remove_object", 1),
        ("2", "die", "dataset_filter_object", 2),
        ("1", "die", "dataset_filter_object", 1),
        ("1", "run", "dataset_remove_object", 0),
    ],
)
def test_filter_remove_by_objects(
    aclient, dataset, obj_id, model_name, endpoint, total_measurements
):
    aclient.post(
        url_for(
            f"frontend.{endpoint}",
            dataset_id=dataset.id,
            obj_id=obj_id,
            model_name=model_name,
        )
    )
    assert len(dataset.measurements) == total_measurements


def _clean_bad_measurements_and_get_measurement_count(aclient, dataset):
    aclient.post(
        url_for("frontend.dataset_overview_bad_measurements", dataset_id=dataset.id)
    )

    return len(dataset.measurements)


def test_unmark_flag_is_bad(dataset):
    request.method = "GET"
    request.args = {"measurement_id": models.Measurement.query.first().id}
    measurement_id = request.args.get("measurement_id")
    data = models.Measurement.query.get_or_404(measurement_id)

    data.is_bad = True
    models.db.session.add(data)
    models.db.session.commit()

    mark_measurement_as_good(dataset.id)

    assert models.Measurement.query.get_or_404(measurement_id).is_bad is False
