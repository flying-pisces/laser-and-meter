"""
Code to track cloud jobs triggered through AWS Lambda.
"""

import datetime
from flask import session
from maskhub import models
from maskhub.models import CloudJob, CloudJobStatus, MaskhubUser


def submit_and_get_cloud_job_id(data: dict) -> int:
    submitted_val = models.CloudJobStatus.submitted.value
    filtered_data = _filter_extra_keys(data)
    cloudjob = models.CloudJob(**filtered_data, status=submitted_val)

    if not cloudjob.submitter_id:
        try:
            cloudjob.submitter_id = _get_current_user_id()
        except (KeyError, RuntimeError):
            cloudjob.submitter_id = _get_lambda_user_id()

    models.db.session.add(cloudjob)
    models.db.session.commit()

    return cloudjob.id


def set_message_body(job_id: int, message_body: dict):
    cloudjob = _get_cloud_job_by_id(job_id)
    cloudjob.message_body = message_body
    models.db.session.add(cloudjob)
    models.db.session.commit()


def set_running_status_and_calculate_cold_start(job_id: int):
    _update_cloud_job_status(job_id, CloudJobStatus.running.value, update_cold_start=True)


def set_step_and_progress(job_id: int, step: str, percent_complete: int):
    cloudjob = _get_cloud_job_by_id(job_id)

    if cloudjob.status != CloudJobStatus.running.value:
        raise ValueError("Can only update progress on running jobs")

    cloudjob.step = step
    cloudjob.percent_complete = percent_complete
    models.db.session.add(cloudjob)
    models.db.session.commit()


def set_completed_status_and_calculate_duration(job_id: int):
    _update_cloud_job_status(job_id, CloudJobStatus.completed.value)


def set_failed_status_and_exception(job_id: int, exception: str):
    _update_cloud_job_status(job_id, CloudJobStatus.failed.value, exception)


def _update_cloud_job_status(job_id: int, status: str, exception: str = None, update_cold_start: bool = False):
    """
    Helper function that updates cloud job status and calculates
    different duration fields depending on the `update_cold_start` parameter
    """
    cloudjob = _get_cloud_job_by_id(job_id)
    cloudjob.updated_at = datetime.datetime.utcnow()
    cloudjob.status = status

    if update_cold_start:
        cloudjob.cold_start_duration = cloudjob.updated_at - cloudjob.submitted_at
    else:
        cloudjob.duration = cloudjob.updated_at - cloudjob.submitted_at

    if exception:
        cloudjob.exception = exception

    if cloudjob.status == CloudJobStatus.completed.value and cloudjob.percent_complete != 100:
        cloudjob.percent_complete = 100

    models.db.session.add(cloudjob)
    models.db.session.commit()


def _filter_extra_keys(data: dict) -> dict:
    return {k: v for k, v in data.items() if k in ["job_type", "target_model", "name", "submitter_id"]}


def _get_cloud_job_by_id(job_id: int) -> models.CloudJob:
    return models.db.session.query(CloudJob).filter(CloudJob.id == job_id).one()


def _get_current_user_id() -> int:
    """If trigger through frontend, then get current user"""
    return models.db.session.query(MaskhubUser).filter(MaskhubUser.username == session["user"]["preferred_username"]).one().id


def _get_lambda_user_id() -> int:
    """If triggered through API, then get lambda user"""
    return _get_lambda_user().id


def _get_lambda_user() -> models.MaskhubUser:
    return models.db.session.query(MaskhubUser).filter(MaskhubUser.name == "AWS Lambda").one()
