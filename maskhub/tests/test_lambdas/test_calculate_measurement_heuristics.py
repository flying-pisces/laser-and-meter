import json
import pytest
from flask import current_app
from maskhub import models
from maskhub.heuristics import (
    calculate_measurement_heuristics,
    trigger_measurement_heuristics_job,
)
from maskhub.lambdas.heuristics.calculate_measurement_heuristics import lambda_handler
from typing import Union
from unittest.mock import ANY


@pytest.fixture
def job_meta(measurement, cloud_job):
    return {
        "measurement_id": measurement.id,
        "job_type": models.CloudJobType.heuristic.value,
        "target_model": models.Measurement.model_name,
        "name": "TestName",
        "job_id": cloud_job.id,
    }


def test_trigger_queue_with_function(measurement, mocker):
    mock_trigger_queue = mocker.patch("maskhub.jobs.enqueue_or_trigger")

    trigger_measurement_heuristics_job(measurement.id)

    mock_trigger_queue.assert_called()
    mock_trigger_queue.assert_any_call(
        calculate_measurement_heuristics, name=ANY, message_body=ANY
    )


def test_run_lambda(mocker, job_meta, heuristic, measurement):
    mocker.patch("maskhub.lambdas.get_lambda_context", current_app.app_context)
    mocker.patch("maskhub.models.db.engine.dispose")
    heuristic_results = _get_measurement_heuristic_results(job_meta["measurement_id"])
    assert not heuristic_results

    event = {"Records": [{"body": json.dumps(job_meta)}]}
    lambda_handler(event, None)

    heuristic_results = _get_measurement_heuristic_results(job_meta["measurement_id"])
    assert heuristic_results
    assert heuristic_results.success


def _get_measurement_heuristic_results(
    meas_id: int,
) -> Union[models.HeuristicResult, None]:
    return models.HeuristicResult.query.filter(
        models.HeuristicResult.measurement_id == meas_id
    ).one_or_none()
