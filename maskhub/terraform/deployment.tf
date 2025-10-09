locals {
    container_name = "maskhub-container-${var.environment}"
    container_port = 5000
}

resource aws_ecs_cluster maskhub_ecs_cluster {
    name = "maskhub-ecs-cluster-${var.environment}"
}

resource aws_ecs_task_definition maskhub_ecs_task {
    family = "maskhub-ecs-task-${var.environment}"
    network_mode = "awsvpc"
    requires_compatibilities = ["FARGATE"]
    cpu = var.deployment_task_cpu
    memory = var.deployment_task_memory
    execution_role_arn = aws_iam_role.maskhub_ecs_task_role.arn
    task_role_arn = aws_iam_role.maskhub_ecs_task_role.arn

    container_definitions = jsonencode([
        {
            name = local.container_name
            image = "386907340246.dkr.ecr.us-west-2.amazonaws.com/maskhub:${var.tag}"
            cpu = var.deployment_task_cpu
            memory = var.deployment_task_memory
            stopTimeout = min(var.request_shutdown_timeout, 120)
            portMappings = [
                {
                    containerPort = local.container_port
                }
            ],
            "logConfiguration": {
                "logDriver": "awslogs",
                "options": {
                    "awslogs-group": aws_cloudwatch_log_group.maskhub_task_lg.name
                    "awslogs-stream-prefix": "maskhub-task-lg-stream-${var.environment}",
                    "awslogs-region": "${var.deployment_task_logs_region}"
                }
            },
            environment = [
                {"name": "MASKHUB_ENVIRONMENT", "value": var.environment},
                {"name": "MASKHUB_WORKERS", "value": tostring(var.deployment_task_workers)},
                {"name": "MASKHUB_THREADS_PER_WORKER", "value": tostring(var.deployment_task_threads_per_worker)},
            ]
        }
    ])
    runtime_platform {
        operating_system_family = "LINUX"
        cpu_architecture = "X86_64"
    }
}

resource aws_ecs_service maskhub_ecs_service {
    name = "maskhub-ecs-service-${var.environment}"
    cluster = aws_ecs_cluster.maskhub_ecs_cluster.id
    task_definition = aws_ecs_task_definition.maskhub_ecs_task.id
    desired_count = var.deployment_service_task_count
    deployment_maximum_percent = var.deployment_service_deployment_max_percent
    launch_type = "FARGATE"
    force_new_deployment = true
    propagate_tags = "SERVICE"

    network_configuration {
        subnets = [
            data.aws_subnet.private_main_2a.id,
            data.aws_subnet.private_main_2b.id
        ]
        security_groups = [aws_security_group.maskhub_ecs_sg.id]
        assign_public_ip = false
    }

    load_balancer {
        target_group_arn = aws_lb_target_group.maskhub_alb_tg.arn
        container_name = local.container_name
        container_port = local.container_port
    }
}

resource aws_appautoscaling_target maskhub_ecs_service_target {
    count = var.deployment_service_autoscale ? 1 : 0
    min_capacity = var.deployment_service_task_count
    max_capacity = ceil(var.deployment_service_task_count * (var.deployment_service_deployment_max_percent / 100))
    resource_id = "service/${aws_ecs_cluster.maskhub_ecs_cluster.name}/${aws_ecs_service.maskhub_ecs_service.name}"
    scalable_dimension = "ecs:service:DesiredCount"
    service_namespace = "ecs"
}

resource aws_appautoscaling_policy maskhub_ecs_service_memory {
    count = var.deployment_service_autoscale ? 1 : 0
    name = "memory"
    policy_type = "TargetTrackingScaling"
    
    resource_id = aws_appautoscaling_target.maskhub_ecs_service_target[0].resource_id
    scalable_dimension = aws_appautoscaling_target.maskhub_ecs_service_target[0].scalable_dimension
    service_namespace = aws_appautoscaling_target.maskhub_ecs_service_target[0].service_namespace

    target_tracking_scaling_policy_configuration {
        predefined_metric_specification {
            predefined_metric_type = "ECSServiceAverageMemoryUtilization"
        }
        
        target_value = var.deployment_service_autoscale_avg_memory_target
        scale_in_cooldown = var.deployment_service_autoscale_task_reduction_cooldown
        scale_out_cooldown = var.deployment_service_autoscale_task_increase_cooldown
    }
}

resource aws_appautoscaling_policy maskhub_ecs_service_cpu {
    count = var.deployment_service_autoscale ? 1 : 0
    name = "cpu"
    policy_type = "TargetTrackingScaling"
    
    resource_id = aws_appautoscaling_target.maskhub_ecs_service_target[0].resource_id
    scalable_dimension = aws_appautoscaling_target.maskhub_ecs_service_target[0].scalable_dimension
    service_namespace = aws_appautoscaling_target.maskhub_ecs_service_target[0].service_namespace
    
    target_tracking_scaling_policy_configuration {
        predefined_metric_specification {
            predefined_metric_type = "ECSServiceAverageCPUUtilization"
        }
        
        target_value = var.deployment_service_autoscale_avg_cpu_target
        scale_in_cooldown = var.deployment_service_autoscale_task_reduction_cooldown
        scale_out_cooldown = var.deployment_service_autoscale_task_increase_cooldown
    }
}