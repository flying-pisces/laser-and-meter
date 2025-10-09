import json
import pytest
from flask import current_app
from maskhub import models
from maskhub.analysis_functions import (
    evaluate_analysis_function,
    trigger_analysis_function_job,
    _trigger_evaluate_analysis_function_job,
    get_default_args,
    MODEL_FUNCTION_MAPPING,

)
from maskhub.lambdas.analysis.evaluate_analysis_function import lambda_handler
from unittest.mock import ANY


@pytest.fixture
def job_meta(measurement, cloud_job):
    return {
        "function_name": "device_group_column_mean",
        "parameters": {"measurement_id": measurement.id, "col_name": "wavelength_m"},
        "job_type": models.CloudJobType.heuristic.value,
        "target_model": models.Measurement.model_name,
        "name": "TestName",
        "job_id": cloud_job.id,
    }


@pytest.fixture()
def analysis_details(measurement):
    return {
        "model_name": "measurement",
        "model_id": measurement.id,
        "function_name": "device_group_column_mean",
        "parameters": json.dumps({"measurement_id": measurement.id, "col_name": "wavelength_m"}),
    }


def test_trigger_queue_with_function(measurement, analysis_details, mocker):
    mock_trigger_queue = mocker.patch("maskhub.jobs.enqueue_or_trigger")

    trigger_analysis_function_job(**analysis_details)

    mock_trigger_queue.assert_called()
    mock_trigger_queue.assert_any_call(evaluate_analysis_function, name=ANY, message_body=ANY)


def test_trigger_evaluate_analysis_function_job(measurement, mocker):
    mock_trigger_queue = mocker.patch("maskhub.jobs.enqueue_or_trigger")
    additional_analysis_details = {
        "evaluation_function": evaluate_analysis_function,
        "model_name": "measurement",
        "model_id": measurement.id,
        "function_name": "device_group_column_mean",
        "parameters": json.dumps({"measurement_id": measurement.id, "col_name": "wavelength_m", "UNEXPECTED_ADDITIONAL_PARAM": 0xDEADBEEF}),
    }

    # mock calling the job with a parameter UNEXPECTED_ADDITIONAL_PARAM not included in the default params
    assert "UNEXPECTED_ADDITIONAL_PARAM" not in \
        get_default_args(MODEL_FUNCTION_MAPPING[additional_analysis_details["model_name"]][additional_analysis_details["function_name"]])
    _trigger_evaluate_analysis_function_job(**additional_analysis_details)

    # check the mock call for the added parameter
    mock_trigger_queue.assert_called()
    validate_manifest_call_args = mock_trigger_queue.call_args
    assert "UNEXPECTED_ADDITIONAL_PARAM" not in validate_manifest_call_args.kwargs["message_body"]["parameters"].keys()


def test_run_lambda(mocker, job_meta, measurement):
    mocker.patch("maskhub.lambdas.get_lambda_context", current_app.app_context)
    mocker.patch("maskhub.models.db.engine.dispose")

    assert not models.Analysis.query.one_or_none()

    event = {"Records": [{"body": json.dumps(job_meta)}]}
    lambda_handler(event, None)

    assert models.Analysis.query.one_or_none()
