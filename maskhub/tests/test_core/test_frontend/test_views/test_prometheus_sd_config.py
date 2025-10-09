import boto3
import pytest
from flask import current_app, url_for
from moto import mock_aws


CLUSTER_NAME = "maskhub-ecs-cluster-testing"
TASK_DEFINITION_NAME = "test-task"
CONTAINER_PORT = 5000


@pytest.fixture()
def setup_aws(app):
    with mock_aws():
        ec2_client = boto3.client("ec2", region_name="us-west-2")
        ecs_client = boto3.client("ecs", region_name="us-west-2")

        vpc_response = ec2_client.create_vpc(CidrBlock="10.0.0.0/16")
        vpc_id = vpc_response["Vpc"]["VpcId"]

        subnet_response = ec2_client.create_subnet(
            VpcId=vpc_id, CidrBlock="10.0.1.0/24"
        )
        subnet_id = subnet_response["Subnet"]["SubnetId"]

        sg_response = ec2_client.create_security_group(
            GroupName="test-sg", Description="Test security group", VpcId=vpc_id
        )
        security_group_id = sg_response["GroupId"]

        ecs_client.create_cluster(clusterName=CLUSTER_NAME)
        ecs_client.register_task_definition(
            family=TASK_DEFINITION_NAME,
            containerDefinitions=[
                {
                    "name": "test-container",
                    "image": "nginx",
                    "memory": 128,
                    "cpu": 1,
                    "portMappings": [{"containerPort": CONTAINER_PORT}]
                }
            ],
            requiresCompatibilities=["FARGATE"],
            networkMode="awsvpc",
            memory="512",
            cpu="256",
        )
        yield subnet_id, security_group_id


@pytest.fixture()
def single_task_service(setup_aws):
    subnet_id, security_group_id = setup_aws
    current_app.ecs_client.run_task(
        cluster=CLUSTER_NAME,
        taskDefinition=TASK_DEFINITION_NAME,
        launchType="FARGATE",
        networkConfiguration={
            "awsvpcConfiguration": {
                "subnets": [subnet_id],
                "securityGroups": [security_group_id],
                "assignPublicIp": "ENABLED",
            }
        },
    )


@pytest.fixture()
def multi_task_service(setup_aws):
    subnet_id, security_group_id = setup_aws
    current_app.ecs_client.run_task(
        cluster=CLUSTER_NAME,
        taskDefinition=TASK_DEFINITION_NAME,
        launchType="FARGATE",
        networkConfiguration={
            "awsvpcConfiguration": {
                "subnets": [subnet_id],
                "securityGroups": [security_group_id],
                "assignPublicIp": "ENABLED",
            }
        },
    )
    current_app.ecs_client.run_task(
        cluster=CLUSTER_NAME,
        taskDefinition=TASK_DEFINITION_NAME,
        launchType="FARGATE",
        networkConfiguration={
            "awsvpcConfiguration": {
                "subnets": [subnet_id],
                "securityGroups": [security_group_id],
                "assignPublicIp": "ENABLED",
            }
        },
    )


@pytest.mark.parametrize(
    "service_fixture, expected_task_count",
    [
        pytest.param("single_task_service", 1, id="single_running_task"),
        pytest.param("multi_task_service", 2, id="multiple_running_tasks"),
    ],
    ids=lambda data: data[0]
)
@mock_aws
def test_get_prometheus_sd_config(aclient, request, service_fixture, expected_task_count):
    request.getfixturevalue(service_fixture)

    response = aclient.get(url_for("frontend.prometheus_sd_config"))
    assert response.status_code == 200
    assert response.content_type == "application/json"

    response_data = response.json
    assert len(response_data) == expected_task_count

    for item in response_data:
        labels = item.get("labels")
        assert isinstance(labels, dict)
        assert "ecs_service_name" in labels
        assert "ecs_task_arn" in labels
        assert "instance" in labels
        assert "host" in labels
        assert "app" in labels

        targets = item.get("targets")
        assert [t.split(":")[-1] == CONTAINER_PORT for t in targets]
        assert isinstance(targets, list)
        assert len(targets) == 1


@mock_aws
def test_get_prometheus_sd_config_succeeds_with_no_running_tasks(aclient, setup_aws):
    response = aclient.get(url_for("frontend.prometheus_sd_config"))
    assert response.status_code == 200
    assert response.content_type == "application/json"
    assert response.json == []
