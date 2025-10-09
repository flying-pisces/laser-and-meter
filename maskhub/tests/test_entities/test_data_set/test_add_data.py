import pytest
from flask import url_for
from maskhub import models
from werkzeug.datastructures import MultiDict


@pytest.fixture()
def dataset(project, user):
    dataset = models.DataSet(
        **{"name": "testdataset", "project_id": project.id, "owner_id": user.id}
    )
    models.db.session.add(dataset)
    models.db.session.commit()
    return dataset


def test_add_run_card(
        aclient,
        ignored_csrf,
        dataset,
        run_1,
        measurement_1,
        measurement_2,
        measurement_3
):
    form_data = MultiDict({
        "run": run_1.id,
        "submit": True
    })
    assert len(dataset.measurements) == 0

    response = aclient.post(url_for("frontend.dataset_add_add_run", dataset_id=dataset.id), data=form_data)

    assert response.status_code == 302
    assert len(dataset.measurements) == 3


@pytest.mark.parametrize("search_string, total_measurements", [
    ("type=spectrum", 4),
    ("run_id=2", 1),
    ("run_id=1", 3),
    ('die_id=1  run_id=1', 1)
])
def test_add_measurements_through_search(
    aclient,
    ignored_csrf,
    dataset,
    run_1,
    run_2,
    measurement_1,
    measurement_2,
    measurement_3,
    measurement_4,
    search_string,
    total_measurements
):
    form_data = MultiDict({
        "search": search_string,
        "submit": True,
    })
    assert len(dataset.measurements) == 0

    response = aclient.post(url_for("frontend.dataset_add_add_arbitrary", dataset_id=dataset.id), data=form_data)

    assert response.status_code == 302
    assert len(dataset.measurements) == total_measurements
