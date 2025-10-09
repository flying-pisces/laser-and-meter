from maskhub import models
from maskhub.entities.test_station.extra_search_data import get_latest_spc_run


def test_get_latest_spc_measurement_four_spc_runs(
    aclient,
    teststation,
    second_teststation,
    measurement,
    second_measurement,
    third_measurement,
    fourth_measurement,
):
    data = get_latest_spc_run([teststation.id, second_teststation.id])

    assert (
        data[teststation.id]["last_spc_run_timestamp"]
        == models.Run.query.get_or_404(second_measurement.run_id).timestamp
    )
    assert data[teststation.id]["overdue"] is True
    assert (
        data[second_teststation.id]["last_spc_run_timestamp"]
        == models.Run.query.get_or_404(fourth_measurement.run_id).timestamp
    )
    assert data[second_teststation.id]["overdue"] is False


def test_get_latest_spc_measurement_two_spc_runs(
    aclient,
    teststation,
    second_teststation,
    measurement,
    second_measurement,
    third_measurement,
    fourth_measurement,
):
    run = models.Run.query.get_or_404(third_measurement.run_id)
    run.is_spc = False
    models.db.session.add(run)

    run = models.Run.query.get_or_404(fourth_measurement.id)
    run.is_spc = False
    models.db.session.add(run)

    models.db.session.commit()

    data = get_latest_spc_run([teststation.id, second_teststation.id])

    assert (
        data[teststation.id]["last_spc_run_timestamp"]
        == models.Run.query.get_or_404(second_measurement.run_id).timestamp
    )
    assert data[teststation.id]["overdue"] is True
    assert second_teststation.id not in data
