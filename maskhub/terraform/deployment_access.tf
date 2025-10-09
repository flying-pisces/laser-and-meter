resource aws_iam_role maskhub_ecs_task_role {
    name = "maskhub-ecs-task-${var.environment}-role"
    permissions_boundary = "arn:aws:iam::386907340246:policy/maskhub-ci-delegated-boundary"
    assume_role_policy = jsonencode({
        Version = "2012-10-17"
        Statement = [
            {
                Effect = "Allow"
                Principal = {
                    Service = "ecs-tasks.amazonaws.com"
                }
                Action = "sts:AssumeRole"
            }
        ]
    })
    description = "An IAM role for all ECS tasks to assume within MaskHub's ${var.environment} cluster."
}

resource aws_cloudwatch_log_group maskhub_task_lg {
  name = "maskhub-task-lg-${var.environment}"
}

resource aws_iam_role_policy_attachment maskhub_task_log_group {
  role       = aws_iam_role.maskhub_ecs_task_role.name
  policy_arn = aws_iam_policy.maskhub_logs_access.arn
}

resource aws_iam_role_policy_attachment maskhub_task_secrets {
  role       = aws_iam_role.maskhub_ecs_task_role.name
  policy_arn = aws_iam_policy.maskhub_secret_access.arn
}

resource aws_iam_role_policy_attachment maskhub_task_ecr {
  role       = aws_iam_role.maskhub_ecs_task_role.name
  policy_arn = aws_iam_policy.maskhub_ecr_access.arn
}

resource aws_iam_role_policy_attachment maskhub_task_sqs {
  role       = aws_iam_role.maskhub_ecs_task_role.name
  policy_arn = aws_iam_policy.maskhub_sqs_access.arn
}

resource aws_iam_role_policy_attachment maskhub_task_s3 {
  role       = aws_iam_role.maskhub_ecs_task_role.name
  policy_arn = aws_iam_policy.maskhub_s3_buckets_access.arn
}

resource aws_iam_role_policy_attachment maskhub_task_elasticache {
  role       = aws_iam_role.maskhub_ecs_task_role.name
  policy_arn = aws_iam_policy.maskhub_elasticache_access.arn
}

resource aws_iam_role_policy_attachment maskhub_task_information_access {
  role       = aws_iam_role.maskhub_ecs_task_role.name
  policy_arn = aws_iam_policy.maskhub_ecs_tasks_access.arn
}
