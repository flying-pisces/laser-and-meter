import json
import pytest
from flask import current_app
from maskhub.core.aws import trigger_queue
from maskhub.models import CloudJobType, Mask


@pytest.fixture
def job_meta(cloud_job):
    return {
        "job_type": CloudJobType.storage.value,
        "target_model": Mask.model_name,
        "name": "TestName",
        "job_id": cloud_job.id,
    }


def test_send_queue_message(mocker, job_meta, sqs_client, queue_name, test_queue):
    mocker.patch.object(current_app, "sqs_client", sqs_client)
    assert len(test_queue.receive_messages()) == 0

    trigger_queue(
        queue_name, json.dumps(job_meta), env=current_app.config["ENVIRONMENT"]
    )
    messages = test_queue.receive_messages()

    assert len(messages) > 0
    assert json.loads(messages[0].body) == job_meta
