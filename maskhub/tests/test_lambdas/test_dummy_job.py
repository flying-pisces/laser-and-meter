import json
import pytest
import uuid
from contextlib import contextmanager
from flask import current_app
from maskhub.lambdas.app_storage.dummy_job import lambda_handler
from maskhub.models import CloudJob, CloudJobType
from maskhub.jobs import dummy_job, trigger_dummy_job
from unittest.mock import ANY


@contextmanager
def not_raises():
    try:
        yield
    except Exception as e:
        pytest.fail(f"Code raised an exception: {repr(e)}")


@pytest.fixture
def job_meta(cloud_job):
    return {
        "unique_id": str(uuid.uuid4()),
        "job_type": CloudJobType.storage.value,
        "target_model": CloudJob.model_name,
        "name": "TestJobName",
        "job_id": cloud_job.id,
    }


def test_trigger_queue_with_function(mocker):
    mock_trigger_queue = mocker.patch("maskhub.jobs.enqueue_or_trigger")

    trigger_dummy_job()

    mock_trigger_queue.assert_called()
    mock_trigger_queue.assert_any_call(dummy_job, name=ANY, message_body=ANY)


def test_run_lambda(mocker, job_meta):
    mocker.patch("maskhub.lambdas.get_lambda_context", current_app.app_context)
    mocker.patch("maskhub.models.db.engine.dispose")

    event = {"Records": [{"body": json.dumps(job_meta)}]}

    with not_raises():
        lambda_handler(event, None)
