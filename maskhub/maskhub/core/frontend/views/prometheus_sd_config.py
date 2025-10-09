"""
Exposes ECS targets for prometheus to pull and aggregate metrics from the various tasks (servers).
"""

from flask import current_app
from maskhub.core.aws import (
    get_ecs_task_arns,
    get_task_info_from_task_arns
)


def init(bp):
    bp.add_url_rule(
        "/prometheus_sd_config",
        endpoint="prometheus_sd_config",
        view_func=get_prometheus_sd_config,
        methods=["GET"],
    )


def get_prometheus_sd_config():
    cluster_name = f"maskhub-ecs-cluster-{current_app.config['ENVIRONMENT']}"
    tasks_arn = get_ecs_task_arns(cluster_name=cluster_name, desiredStatus='RUNNING')
    if not tasks_arn:
        return []
    return get_task_info_from_task_arns(cluster_name, tasks_arn)
