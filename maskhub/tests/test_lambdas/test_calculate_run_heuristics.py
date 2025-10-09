import json
import pytest
from flask import current_app
from maskhub import models
from maskhub.heuristics import calculate_run_heuristics, trigger_run_heuristics_job
from maskhub.lambdas.heuristics.calculate_run_heuristics import lambda_handler
from unittest.mock import ANY


@pytest.fixture
def job_meta(run, cloud_job):
    return {
        "run_id": run.id,
        "job_type": models.CloudJobType.heuristic.value,
        "target_model": models.Run.model_name,
        "name": "TestName",
        "job_id": cloud_job.id,
    }


@pytest.fixture
def second_run_measurement(run, die, device):
    return _create_measurement(31, run, die, device)


def _create_measurement(num, run, die, device):
    data = dict(
        type="spectrum",
        device_id=device.id,
        die_id=die.id,
        run_id=run.id,
        sequence=1,
        idempotency_hash=num,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        format="json",
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.commit()
    return models.Measurement.query.filter(
        models.Measurement.idempotency_hash == num
    ).one()


def test_trigger_queue_with_function(measurement, mocker):
    mock_trigger_queue = mocker.patch("maskhub.jobs.enqueue_or_trigger")

    trigger_run_heuristics_job(measurement)

    mock_trigger_queue.assert_called()
    mock_trigger_queue.assert_any_call(
        calculate_run_heuristics, name=ANY, message_body=ANY
    )


def test_run_lambda(database, aclient, mocker, job_meta, measurement, second_run_measurement, heuristic):
    mocker.patch("maskhub.lambdas.get_lambda_context", current_app.app_context)
    mocker.patch("maskhub.heuristics.requests", aclient)
    mocker.patch("maskhub.models.db.engine.dispose")

    heuristic_results = _get_run_heuristic_results(job_meta["run_id"])
    assert not heuristic_results

    event = {"Records": [{"body": json.dumps(job_meta)}]}
    lambda_handler(event, None)

    heuristic_results = _get_run_heuristic_results(job_meta["run_id"])
    assert len(heuristic_results) == 2
    assert all([m.heuristic_results[0].success for m in heuristic_results])


def _get_run_heuristic_results(run_id: int) -> list:
    run_measurements = models.Measurement.query.filter(
        models.Measurement.run_id == run_id
    )
    run_heuristic_results = run_measurements.join(
        models.HeuristicResult,
        models.HeuristicResult.measurement_id == models.Measurement.id,
    ).all()

    return run_heuristic_results
