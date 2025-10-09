import inspect
import json
import time
import uuid
from typing import Callable, Optional, Tuple
from flask import current_app
from maskhub.core.aws import trigger_queue
from maskhub.core.cloud_jobs.tracking import (
    set_message_body,
    set_step_and_progress,
    submit_and_get_cloud_job_id,
)
from maskhub import models


def init_app(app):
    """Nothing to do"""
    pass


def dummy_job(unique_id, job_id=None) -> None:
    """For debugging purposes"""
    for i in range(10):
        time.sleep(0.1)
        set_progress(i * 10, "Running", job_id)

    set_progress(100, f"Done with job {unique_id}", job_id)


def trigger_dummy_job() -> None:
    job_type = models.CloudJobType.storage.value
    unique_id = str(uuid.uuid4())
    message_body = dict(
        unique_id=unique_id, job_type=job_type, target_model=models.CloudJob.model_name
    )
    enqueue_or_trigger(dummy_job, name=f"Test job {unique_id}", message_body=message_body)


def set_progress(progress, message=None, job_id=None) -> None:
    """
    Sets progress on the current Lambda function and adds a step
    description. Not required but recommended to use.
    """
    _validate_job_progress(progress)

    if current_app.is_lambda_context and job_id is not None:
        set_step_and_progress(job_id, message, progress)


def enqueue_or_trigger(function: Callable, name: str, message_body: Optional[dict] = None) -> Optional[int]:
    """
    Enqueues a function to be triggered by AWS Lambda (staging/prod) or triggers the function synchronously (local dev).
    The function name must match both the Lambda function name and the triggered SQS queue name.

    Keyword arguments must contain the following:
      * job_type (str): Type of job defined in the 'models.CloudJobType' enum.
      * target_model (str): Database model name the job is running for ('mask', 'run', etc.)

    Returns a cloudjob ID if the function was triggered by AWS Lambda.
    """
    message_body = message_body or {}
    lambda_functions = current_app.config.get("ENABLED_LAMBDA_BACKGROUND_FUNCTIONS", [])
    func_name = function.__name__.replace("_", "-")
    _validate_meta_job_type_and_target_model(message_body)
    message_body["name"] = name

    if func_name in lambda_functions:
        job_id = submit_and_get_cloud_job_id(message_body)
        message_body["job_id"] = job_id
        set_message_body(job_id, message_body)
        trigger_queue(func_name, json.dumps(message_body), current_app.config["ENVIRONMENT"])
        return job_id
    else:
        current_app.logger.info(f"Running job '{name}' synchronously")
        args, kwargs = extract_function_args_and_kwargs(function, message_body)
        function(*args, **kwargs)


def extract_function_args_and_kwargs(func: Callable, message_body: dict) -> Tuple[list, dict]:
    """
    Given a function and a message body, extracts all relevant positional and keyword arguments
    for that function contained within the message body.
    """
    signature = inspect.signature(func)

    function_args = []
    function_kwargs = {}

    for param_name, param in signature.parameters.items():
        if param_name in message_body and param.default is not inspect.Parameter.empty:
            function_kwargs[param_name] = message_body[param_name]
        elif param_name in message_body and param.default is inspect.Parameter.empty:
            function_args.append(message_body[param_name])

    return function_args, function_kwargs


def _validate_job_progress(percent_completion: int) -> None:
    if not (isinstance(percent_completion, int) and 0 <= percent_completion <= 100):
        raise ValueError("Progress set must be an integer between 0 and 100")


def _validate_meta_job_type_and_target_model(message_body: dict) -> None:
    job_type_values = [
        models.CloudJobType[i].value for i in models.CloudJobType.__members__.keys()
    ]
    if message_body.get("job_type") not in job_type_values:
        raise InvalidJobTypeException(f"Invalid job type: {message_body.get('job_type')}")

    if not models.lookup(message_body.get("target_model")):
        raise InvalidTargetModelException(
            f"Invalid target model: {message_body.get('target_model')}"
        )


class InvalidJobTypeException(Exception):
    pass


class InvalidTargetModelException(Exception):
    pass
