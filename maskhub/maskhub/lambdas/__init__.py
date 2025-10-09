import json
import logging
import traceback
from maskhub import create_app, models
from functools import wraps
from flask import current_app
from maskhub.core.cloud_jobs.tracking import (
    set_completed_status_and_calculate_duration,
    set_failed_status_and_exception,
    set_running_status_and_calculate_cold_start,
)
from sqlalchemy.exc import PendingRollbackError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

app = None


def get_lambda_context():
    global app
    if not app:
        app = create_app()
        app.is_lambda_context = True

    return app.app_context()


def lambda_background_job(logger_name: str):
    """A decorator for lambda functions that handles job status and exception tracking"""

    def decorator(f):
        @wraps(f)
        def wrapper(event, context):
            with get_lambda_context():
                message_body = json.loads(event["Records"][0]["body"])
                job_id = message_body["job_id"]

                if current_app.is_lambda_context:
                    _update_job_context_meta(job_id, context)

                try:
                    set_running_status_and_calculate_cold_start(job_id)
                    f(message_body, job_id)
                    set_completed_status_and_calculate_duration(job_id)

                    return {"statusCode": 200}

                except Exception as _:
                    logger = logging.getLogger(logger_name)
                    err = traceback.format_exc()
                    logger.error(err)
                    try:
                        set_failed_status_and_exception(job_id, str(err))
                    except PendingRollbackError:
                        models.db.session.rollback()
                        set_failed_status_and_exception(job_id, str(err))

                    return {"statusCode": 500}
                finally:
                    models.db.session.close()

        return wrapper

    return decorator


def _update_job_context_meta(cloudjob_id, context):
    cloudjob = models.CloudJob.query.get(cloudjob_id)

    context_info = {
        "log_group_name": context.log_group_name,
        "log_stream_name": context.log_stream_name,
        "aws_request_id": context.aws_request_id,
    }
    cloudjob.context_meta = context_info

    models.db.session.add(cloudjob)
    models.db.session.commit()
