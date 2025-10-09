"""
AWS commonalities used across the whole repository.
"""

import boto3
import json
import warnings
from botocore.exceptions import ClientError
from flask import current_app, request
from datetime import timedelta
from datetime import timezone


S3_PREFIX = "s3://"
S3_PREFIX_LENGTH = len(S3_PREFIX)


# Configs
def _get_session(app):
    return boto3.session.Session(region_name="us-west-2")


def _get_sqs_client(app):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return _get_session(app).client("sqs", endpoint_url=app.config["SQS_ENDPOINT_URL"])


def get_s3_client(app):
    return _get_session(app).client("s3")


def _get_logs_client(app):
    return _get_session(app).client("logs")


def _get_ecs_client(app):
    return _get_session(app).client("ecs")


def init_app(app):
    """Called when the app is initialized. Creates a persistent client"""
    app.sqs_client = _get_sqs_client(app)
    app.s3_client = get_s3_client(app)
    app.logs_client = _get_logs_client(app)
    app.ecs_client = _get_ecs_client(app)


# S3
def _get_bucket(bucket):
    if should_store_in_s3(current_app.config["STORAGE"]):
        s3_bucket = current_app.config["STORAGE"][S3_PREFIX_LENGTH:]
    else:
        s3_bucket = None
    return bucket or s3_bucket


def _get_key(key):
    # Check no leading slash
    return key.lstrip("/")


def _obj_from_s3(key, bucket=None):
    return current_app.s3_client.get_object(Bucket=_get_bucket(bucket), Key=_get_key(key))


# Helper used throughout the rest of the repository
def should_store_in_s3(file_storage: str) -> bool:
    return file_storage.startswith(S3_PREFIX)


def get_size(key, bucket=None):
    """Get the size of a file in bytes"""
    bucket = bucket or _get_bucket(bucket)
    try:
        head = current_app.s3_client.head_object(Bucket=bucket, Key=key.lstrip("/"))
        return head["ContentLength"]
    except Exception:
        return -1


def get_etag(key, bucket=None):
    """Get the etag of a file in s3"""
    bucket = bucket or _get_bucket(bucket)

    if not bucket:
        raise ValueError('`bucket` is required as an argument or in current_app.config["STORAGE"]')

    head = current_app.s3_client.head_object(Bucket=bucket, Key=key.lstrip("/"))
    return head["ETag"].strip('"')


def download_from_s3(key, bucket=None):
    """
    Downloads from s3 using boto3 and returns the content.
    If no bucket is specified it will download from the default STORAGE if its an s3 bucket.
    """
    return _obj_from_s3(key, bucket)["Body"]


def upload_to_s3(file_obj, key, bucket=None):
    """
    Uploads to s3 using boto3.
    Expects a file object to upload and a path for where to put it.
    If no bucket is specified it will upload to the default STORAGE if its an s3 bucket.
    """
    current_app.s3_client.upload_fileobj(
        file_obj,
        Bucket=_get_bucket(bucket),
        Key=_get_key(key),
    )


def delete_object_from_s3(key, bucket=None):
    """
    Deletes an object from s3 using boto3.
    Expects a path to a file object to delete.
    If not bucket is specified, it will try to delete the file path on the default STORAGE if its an s3 bucket.
    """
    current_app.s3_client.delete_object(Bucket=_get_bucket(bucket), Key=_get_key(key))


# SecretsManager
def acquire_app_secrets(env: str, region: str) -> dict:
    secretsmanager_client = boto3.client("secretsmanager", region_name=region)
    secret_id = f"maskhub/{env}/config"
    secret_value = secretsmanager_client.get_secret_value(SecretId=secret_id)
    secret_string = secret_value.get("SecretString")
    return json.loads(secret_string)


# Sqs
def get_queue_name(func_name: str, env: str) -> str:
    return f"maskhub-{func_name}-{env}"


def trigger_queue(queue: str, msg: str, env: str) -> None:
    queue_name = get_queue_name(queue, env)
    response = current_app.sqs_client.get_queue_url(QueueName=queue_name)
    queue_url = response["QueueUrl"]
    current_app.sqs_client.send_message(MessageBody=msg, QueueUrl=queue_url)


# CloudWatch Logs
def get_cloud_logs(group_name: str, stream_name: str, request_id: str) -> list[str]:
    try:
        response = current_app.logs_client.get_log_events(logGroupName=group_name, logStreamName=stream_name, startFromHead=True)
        events = response["events"]
        while True:
            prev_token = response["nextForwardToken"]
            response = current_app.logs_client.get_log_events(logGroupName=group_name, logStreamName=stream_name, nextToken=prev_token)
            if response["nextForwardToken"] == prev_token:
                break
            events.extend(response["events"])
    except ClientError:
        return []

    log_collector = [event["message"] for event in events if request_id in event["message"]]

    return log_collector


def fetch_all_log_events(*args, **kwargs):
    """Pages through all the log lines using boto3"""
    events = []
    client = current_app.logs_client
    response = client.filter_log_events(**kwargs, limit=1000)
    events += response["events"]
    while "nextToken" in response.keys():
        currentToken = response["nextToken"]
        response = client.filter_log_events(**kwargs, limit=1000, nextToken=currentToken)
        events += response["events"]
    return events


def fetch_logs_for_cloud_job(cloudjob):
    """Fetch logs for a given cloud job"""
    group_name = cloudjob.context_meta["log_group_name"]
    stream_name = cloudjob.context_meta["log_stream_name"]
    request_id = cloudjob.context_meta["aws_request_id"]
    start_time = cloudjob.submitted_at.replace(tzinfo=timezone.utc) - timedelta(seconds=1)
    end_time = start_time + cloudjob.duration + timedelta(seconds=2) if cloudjob.duration else None
    offset = int(request.args.get("offset", 0))
    start_time += timedelta(hours=offset)
    end_time += timedelta(hours=offset) if end_time else end_time
    events = fetch_all_log_events(
        logGroupName=group_name,
        logStreamNames=[stream_name],
        filterPattern=f"%{request_id}%",
        startTime=int(start_time.timestamp() * 1000),
        endTime=int(end_time.timestamp() * 1000),
    )
    return [e["message"] for e in events]


def get_cloud_logs_for_cloudjob(cloudjob):
    try:
        return fetch_logs_for_cloud_job(cloudjob)
    except ClientError:
        return []


# ECS
def get_ecs_task_arns(cluster_name: str, desiredStatus: str) -> list[str]:
    list_tasks_response = current_app.ecs_client.list_tasks(cluster=cluster_name, desiredStatus=desiredStatus)
    return list_tasks_response.get("taskArns", [])


def get_task_info_from_task_arns(cluster_name: str, task_arns: list[str]) -> list[dict]:
    describe_tasks_response = current_app.ecs_client.describe_tasks(cluster=cluster_name, tasks=task_arns)
    tasks = describe_tasks_response.get("tasks", [])
    tasks_info_list = []

    for task in tasks:
        task_info = {}
        service_name = _get_task_service_name(task)
        task_arn = task["taskArn"]
        private_ip = _get_task_private_ip(task)
        container_port = _get_task_definition_container_port(task["taskDefinitionArn"])

        task_info = {
            "targets": [f"{private_ip}:{container_port}"],
            "labels": {
                "ecs_service_name": service_name,
                "ecs_task_arn": task_arn,
                "instance": task_arn.split("/")[-1],
                "aws_compute_service": "ECS",
                "host": f"maskhub_ecs_{current_app.config['ENVIRONMENT'].lower()}",
                "app": "maskhub",
            },
        }

        tasks_info_list.append(task_info)

    return tasks_info_list


def _get_task_service_name(task: dict) -> str:
    return task.get("group", "").split(":")[-1]


def _get_task_private_ip(task: dict) -> str:
    attachments = task.get("attachments", [])
    for attachment in attachments:
        if attachment["type"] == "ElasticNetworkInterface":
            for detail in attachment["details"]:
                if detail["name"] == "privateIPv4Address":
                    return detail["value"]


def _get_task_definition_container_port(task_definition: str) -> int:
    task_definition_details = current_app.ecs_client.describe_task_definition(taskDefinition=task_definition)
    return task_definition_details["taskDefinition"]["containerDefinitions"][0]["portMappings"][0]["containerPort"]
