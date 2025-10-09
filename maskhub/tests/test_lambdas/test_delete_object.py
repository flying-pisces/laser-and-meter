import json
import pytest
from flask import current_app
from maskhub import models
from maskhub.lambdas.app_storage.delete_object import lambda_handler
from maskhub.models import CloudJobType


@pytest.fixture
def job_metadata(mask_empty, cloud_job):
    return {
        "mask_id": mask_empty.id,
        "job_type": CloudJobType.storage.value,
        "target_model": models.Mask.model_name,
        "name": "TestName",
        "job_id": cloud_job.id,
    }


def test_run_lambda(mocker, job_metadata):
    mocker.patch("maskhub.lambdas.get_lambda_context", current_app.app_context)
    mocker.patch("maskhub.models.db.engine.dispose")

    mask = models.Mask.query.filter(
        models.Mask.id == job_metadata["mask_id"]
    ).one_or_none()
    assert mask

    event = {"Records": [{"body": json.dumps(job_metadata)}]}
    lambda_handler(event, None)

    mask = models.Mask.query.filter(
        models.Mask.id == job_metadata["mask_id"]
    ).one_or_none()
    assert not mask
