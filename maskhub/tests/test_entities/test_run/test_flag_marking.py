import pytest
from flask import url_for
from maskhub import models


@pytest.mark.parametrize(
    "run_name",
    [
        pytest.param(
            "SPC__DUMMY_RUN",
            id="upper_spc_run_name",
        ),
        pytest.param(
            "spc__DUMMY_RUN",
            id="lower_spc_run_name",
        ),
    ],
    ids=lambda data: data[0],
)
def test_spc_flag_based_on_run_name(aclient, project, run_name):
    data = {}
    data["name"] = run_name
    data["project_id"] = project.id
    response = aclient.post(url_for("apiv2.runs"), data=data)

    assert response.status_code == 200
    assert response.json["is_spc"] is True


def test_mark_por(aclient, run, measurement, second_measurement_first_run):
    assert measurement.is_por is False
    assert second_measurement_first_run.is_por is False
    assert run.is_por is False

    flag = dict(
        flag="POR",
    )
    response = aclient.post(url_for("apiv2.run_mark_unmark_flags", id=run.id), data=flag)

    assert response.status_code == 200
    assert models.Measurement.query.get_or_404(measurement.id).is_por is True
    assert models.Measurement.query.get_or_404(second_measurement_first_run.id).is_por is True
    assert models.Run.query.get_or_404(run.id).is_por is True


def test_mark_bad(aclient, run, measurement, second_measurement_first_run):
    assert measurement.is_bad is False
    assert second_measurement_first_run.is_bad is False
    assert run.is_bad is False

    flag = dict(
        flag="BAD",
    )
    response = aclient.post(url_for("apiv2.run_mark_unmark_flags", id=run.id), data=flag)

    assert response.status_code == 200
    assert models.Measurement.query.get_or_404(measurement.id).is_bad is True
    assert models.Measurement.query.get_or_404(second_measurement_first_run.id).is_bad is True
    assert models.Run.query.get_or_404(run.id).is_bad is True


def test_unmark_flags(aclient, run, measurement, second_measurement_first_run):
    assert measurement.is_por is False
    assert measurement.is_bad is False
    assert second_measurement_first_run.is_por is False
    assert second_measurement_first_run.is_bad is False
    assert run.is_por is False
    assert run.is_bad is False

    measurement.is_por = True
    second_measurement_first_run.is_bad = True
    run.is_por = True
    run.is_bad = True
    models.db.session.add(measurement)
    models.db.session.add(second_measurement_first_run)
    models.db.session.commit()

    flag = dict(
        flag="UNMARK",
    )
    response = aclient.post(url_for("apiv2.run_mark_unmark_flags", id=run.id), data=flag)

    assert response.status_code == 200
    assert models.Measurement.query.get_or_404(measurement.id).is_bad is False
    assert models.Measurement.query.get_or_404(measurement.id).is_por is False
    assert models.Measurement.query.get_or_404(second_measurement_first_run.id).is_por is False
    assert models.Measurement.query.get_or_404(second_measurement_first_run.id).is_bad is False
    assert models.Run.query.get_or_404(run.id).is_por is False
    assert models.Run.query.get_or_404(run.id).is_bad is False


def test_mark_unmark_flags_invalid_choice(aclient, run):
    flag = dict(
        flag="INVALID_CHOICE",
    )
    response = aclient.post(url_for("apiv2.run_mark_unmark_flags", id=run.id), data=flag)

    assert response.status_code == 400
    assert (
        response.json["message"]
        == "Invalid Flag choice given! The input should be either POR, BAD or UNMARK."
    )
