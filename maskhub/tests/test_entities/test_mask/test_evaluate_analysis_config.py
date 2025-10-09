import pytest
from maskhub import models
from maskhub.entities.mask.upload import evaluate_analysis_config
from maskhub.entities.mask.frontend import trigger_evaluate_analysis_config_job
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

    trigger_evaluate_analysis_config_job(mask_empty)

    mock_trigger_queue.assert_called()
    mock_trigger_queue.assert_any_call(evaluate_analysis_config, name=ANY, message_body=ANY)
