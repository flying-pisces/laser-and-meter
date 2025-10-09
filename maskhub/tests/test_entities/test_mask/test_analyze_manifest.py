import io
import json
import os
import pytest
from flask import current_app
from maskhub import models
from maskhub.entities.mask.upload import analyze_manifest
from maskhub.entities.mask.frontend import trigger_analyze_manifest_job
from maskhub.entities.mask.cloud_jobs.analyze_manifest import lambda_handler
from maskhub.models import CloudJobType
from unittest.mock import ANY


@pytest.fixture
def job_metadata(mask_empty, user, cloud_job):
    return {
        "mask_id": mask_empty.id,
        "user_id": user.id,
        "job_type": CloudJobType.storage.value,
        "target_model": models.Mask.model_name,
        "name": "TestName",
        "job_id": cloud_job.id,
    }


def test_trigger_queue_with_function(mask_empty, mocker):
    mock_trigger_queue = mocker.patch("maskhub.jobs.enqueue_or_trigger")

    trigger_analyze_manifest_job(mask_empty)

    mock_trigger_queue.assert_called()
    mock_trigger_queue.assert_any_call(analyze_manifest, name=ANY, message_body=ANY)


def test_run_lambda(mocker, job_metadata):
    mocker.patch("maskhub.lambdas.get_lambda_context", current_app.app_context)
    mocker.patch("maskhub.models.db.engine.dispose")
    manifest_file = os.path.join(current_app.config["TEST_DATA_ROOT"], "manifests/example.csv")

    mock_manifest_file = mocker.patch("maskhub.storage.get_manifest_file")
    mock_manifest_file.return_value = io.open(manifest_file, "rb")

    mask = models.Mask.query.filter(models.Mask.id == job_metadata["mask_id"]).one()
    assert not mask.has_manifest

    event = {"Records": [{"body": json.dumps(job_metadata)}]}
    lambda_handler(event, None)

    models.db.session.refresh(mask)
    assert mask.has_manifest
