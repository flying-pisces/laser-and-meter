import json
import pytest
from flask import current_app, url_for
from maskhub import models
from maskhub.entities.test_request.frontend import (
    generate_request_runfile,
    trigger_runfile_generation_job,
)
from maskhub.entities.test_request.cloud_jobs.generate_request_runfile import lambda_handler
from maskhub.models import CloudJobType
from unittest.mock import ANY


@pytest.fixture
def job_metadata(testrequest, cloud_job):
    return {
        "testrequest_id": testrequest.id,
        "job_type": CloudJobType.storage.value,
        "target_model": models.TestRequest.model_name,
        "name": "TestName",
        "job_id": cloud_job.id,
    }


def test_trigger_queue_with_function(aclient, job_metadata, mocker):
    mock_trigger_queue = mocker.patch("maskhub.jobs.enqueue_or_trigger")

    trigger_runfile_generation_job(job_metadata["testrequest_id"])

    mock_trigger_queue.assert_called()
    mock_trigger_queue.assert_any_call(generate_request_runfile, name=ANY, message_body=ANY)


def test_run_lambda(aclient, mocker, populated, job_metadata):
    mocker.patch("maskhub.lambdas.get_lambda_context", current_app.app_context)
    mocker.patch("maskhub.models.db.engine.dispose")
    response = aclient.get(url_for("frontend.download_runfile", testrequest_id=job_metadata["testrequest_id"]))
    response.status_code == 404

    event = {"Records": [{"body": json.dumps(job_metadata)}]}
    lambda_handler(event, None)

    response = aclient.get(url_for("frontend.download_runfile", testrequest_id=job_metadata["testrequest_id"]))
    response.status_code == 200
