from time import sleep

import pytest
from maskhub import models
from maskhub.core.cloud_jobs.tracking import (
    set_completed_status_and_calculate_duration,
    set_failed_status_and_exception,
    set_running_status_and_calculate_cold_start,
    set_step_and_progress,
)


def test_submit_and_get_cloud_job_id(cloud_job):
    assert cloud_job.job_type == "Storage"
    assert cloud_job.target_model == models.Mask.model_name
    assert cloud_job.status == models.CloudJobStatus.submitted.value
    assert cloud_job.id > 0
    assert cloud_job.submitter
    assert cloud_job.submitter_id


def test_set_running_status_and_calculate_cold_start(cloud_job):
    sleep(0.001)

    set_running_status_and_calculate_cold_start(cloud_job.id)

    assert cloud_job.status == models.CloudJobStatus.running.value
    assert not cloud_job.updated_at == cloud_job.submitted_at
    assert cloud_job.cold_start_duration
    assert not cloud_job.duration


def test_set_step_completion_on_running_status(cloud_job):
    set_running_status_and_calculate_cold_start(cloud_job.id)
    job_step = "Initializing"

    set_step_and_progress(cloud_job.id, step=job_step, percent_complete=20)

    assert cloud_job.step == job_step
    assert cloud_job.percent_complete == 20


def test_set_step_completion_fails_on_non_running_status(cloud_job):
    with pytest.raises(ValueError):
        set_step_and_progress(cloud_job.id, step="OK", percent_complete=20)


def test_set_completed_status_and_calculate_duration(cloud_job):
    sleep(0.001)

    set_completed_status_and_calculate_duration(cloud_job.id)

    assert cloud_job.status == models.CloudJobStatus.completed.value
    assert not cloud_job.updated_at == cloud_job.submitted_at
    assert not cloud_job.cold_start_duration
    assert cloud_job.duration
    assert cloud_job.percent_complete == 100


def test_set_failed_status_and_exception(cloud_job):
    sleep(0.001)

    set_failed_status_and_exception(cloud_job.id, "error")

    assert cloud_job.status == models.CloudJobStatus.failed.value
    assert not cloud_job.updated_at == cloud_job.submitted_at
    assert cloud_job.exception == "error"
    assert not cloud_job.cold_start_duration
    assert cloud_job.duration


def test_completed_impact_on_durations_and_timestamps(cloud_job):
    sleep(0.001)

    set_running_status_and_calculate_cold_start(cloud_job.id)

    cold_start_duration_post_submitted = cloud_job.cold_start_duration
    submitted_at_post_submitted = cloud_job.submitted_at
    updated_at_post_submitted = cloud_job.updated_at

    set_completed_status_and_calculate_duration(cloud_job.id)
    _assert_durations_and_timestamps_changes(
        cloud_job,
        submitted_at_post_submitted,
        updated_at_post_submitted,
        cold_start_duration_post_submitted,
    )


def test_failed_impact_on_durations_and_timestamps(cloud_job):
    sleep(0.001)

    set_running_status_and_calculate_cold_start(cloud_job.id)

    cold_start_duration_post_submitted = cloud_job.cold_start_duration
    submitted_at_post_submitted = cloud_job.submitted_at
    updated_at_post_submitted = cloud_job.updated_at

    set_failed_status_and_exception(cloud_job.id, "error")
    _assert_durations_and_timestamps_changes(
        cloud_job,
        submitted_at_post_submitted,
        updated_at_post_submitted,
        cold_start_duration_post_submitted,
    )


def _assert_durations_and_timestamps_changes(
    cloud_job,
    previous_submitted_at,
    previous_updated_at,
    previous_cold_start_duration,
):
    assert cloud_job.submitted_at == previous_submitted_at
    assert cloud_job.updated_at > previous_updated_at
    assert previous_cold_start_duration == cloud_job.cold_start_duration
    assert cloud_job.duration
