data aws_iam_policy_document maskhub_secret_access {
  statement {
    sid = "GetSecrets"
    actions = [
      "secretsmanager:List*",
      "secretsmanager:Describe*",
      "secretsmanager:Get*",
    ]
    resources = [
      "arn:aws:secretsmanager:*:*:secret:maskhub/${var.environment}/*",
    ]
  }
}

resource aws_iam_policy maskhub_secret_access {
  name = "maskhub-secret-access-${var.environment}"
  description = "Permissions needed to get secrets for the MaskHub ${var.environment} config"
  policy = data.aws_iam_policy_document.maskhub_secret_access.json
}

# Staging and prod share the same docker image
data aws_iam_policy_document maskhub_ecr_access {
  statement {
    sid = "PullImage"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:GetDownloadUrlForLayer",
      "ecr:GetRepositoryPolicy",
      "ecr:ListImages",
      "ecr:BatchGetImage",
      "ecr:ListTagsForResource",
    ]
    resources = [
      "arn:aws:ecr:*:*:repository/maskhub*",
      "arn:aws:ecr:*:*:repository/maskhub:*",
    ]
  }
  statement {
    sid = "GetECRAuthToken"
    actions = [
      "ecr:GetAuthorizationToken"
    ]
    resources = [
      "*"
    ]
  }
}

resource aws_iam_policy maskhub_ecr_access {
  name = "maskhub-ecr-access-${var.environment}"
  description = "Permissions needed to get the MaskHub ECR image"
  policy = data.aws_iam_policy_document.maskhub_ecr_access.json
}

data aws_iam_policy_document maskhub_sqs_access {
  statement {
    sid = "ReadMessages"
    actions = [
      "sqs:ReceiveMessage",
      "sqs:DeleteMessage",
      "sqs:GetQueueAttributes",
      "sqs:SendMessage",
      "sqs:SendMessageBatch",
      "sqs:SetQueueAttributes",
      "sqs:GetQueueUrl",
      "sqs:List*",
    ]
    resources = [
      "arn:aws:sqs:*:*:maskhub*-${var.environment}",
    ]
  }
}

resource aws_iam_policy maskhub_sqs_access {
  name = "maskhub-sqs-access-${var.environment}"
  description = "Permissions needed to get MaskHub ${var.environment} SQS messages"
  policy = data.aws_iam_policy_document.maskhub_sqs_access.json
}

data aws_iam_policy_document maskhub_s3_buckets_access {
  statement {
    sid = "S3Access"
    actions = [
      "s3:AbortMultipartUpload",
      "s3:DeleteObject",
      "s3:DeleteObjectVersion",
      "s3:DeleteObjectTagging",
      "s3:DeleteObjectVersionTagging",
      "s3:GetObject",
      "s3:GetObjectAcl",
      "s3:GetObjectAttributes",
      "s3:GetObjectTorrent",
      "s3:GetObjectTagging",
      "s3:GetObjectVersion",
      "s3:GetObjectVersionAcl",
      "s3:GetObjectVersionAttributes",
      "s3:GetObjectVersionTagging",
      "s3:GetObjectVersionTorrent",
      "s3:ListBucket",
      "s3:ListBucketMultipartUploads",
      "s3:ListMultipartUploadParts",
      "s3:PutObject",
      "s3:PutObjectAcl",
      "s3:PutObjectVersionTagging",
      "s3:PutObjectVersionAcl",
      "s3:PutObjectTagging",
    ]
    resources = [
      "arn:aws:s3:::${var.s3_bucket_name}",
      "arn:aws:s3:::${var.s3_bucket_name}/*",
      "arn:aws:s3:::analytics-mbe-data-warehouse",
      "arn:aws:s3:::analytics-mbe-data-warehouse/*",
    ]
  }
}

resource aws_iam_policy maskhub_s3_buckets_access {
  name = "maskhub-s3-access-${var.environment}"
  description = "Permissions needed for the MaskHub ${var.environment} S3 buckets"
  policy = data.aws_iam_policy_document.maskhub_s3_buckets_access.json
}

data aws_iam_policy_document maskhub_elasticache_access {
  statement {
    sid = "ElasticacheAccess"
    actions = [
      "elasticache:Connect",
    ]
    resources = [
      "arn:aws:elasticache:*:*:maskhub-redis-${var.environment}*",
    ]
  }
}

resource aws_iam_policy maskhub_elasticache_access {
  name = "maskhub-elasticache-access-${var.environment}"
  description = "Permissions needed for elasticache for MaskHub ${var.environment}"
  policy = data.aws_iam_policy_document.maskhub_elasticache_access.json
}

data aws_iam_policy_document maskhub_logs_access {
  statement {
    sid = "LogEventsPolicy"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
      "logs:GetLogEvents",
      "logs:FilterLogEvents"
    ]
    resources = [
      "arn:aws:logs:*:*:log-group:maskhub*-${var.environment}:*",
      "arn:aws:logs:*:*:log-group:maskhub*-${var.environment}:log-stream:*/*",
      "arn:aws:logs:*:*:log-group:/aws/*/maskhub*-${var.environment}:log-stream*",
      "arn:aws:logs:*:*:log-group:/aws/*/maskhub*-${var.environment}:log-stream:*/*",
    ]
  }
}

resource aws_iam_policy maskhub_logs_access {
  name = "maskhub-logs-access-${var.environment}"
  description = "Permissions needed for the MaskHub ${var.environment} logs"
  policy = data.aws_iam_policy_document.maskhub_logs_access.json
}

data aws_iam_policy_document maskhub_ecs_tasks_access {
  statement {
    sid = "ECSTasksInfoPolicy"
    actions = [
      "ecs:ListTasks",
      "ecs:DescribeTasks",
    ]
    resources = [
      "arn:aws:ecs:*:*:task/maskhub-ecs-cluster-${var.environment}*/*",
      "arn:aws:ecs:*:*:task-definition/maskhub-ecs-task-${var.environment}*:*",
      "arn:aws:ecs:*:*:container-instance/maskhub-ecs-cluster-${var.environment}*/*",
    ]
  }
  statement {
    sid = "UnscopedTaskDefinitionPolicy"
    actions = [
      "ecs:ListTaskDefinitions",
      "ecs:ListTaskDefinitionFamilies",
      "ecs:DescribeTaskDefinition",
    ]
    resources = ["*"]
  }
}

resource aws_iam_policy maskhub_ecs_tasks_access {
  name = "maskhub-ecs-tasks-access-${var.environment}"
  description = "Permissions needed for gathering information on the MaskHub ${var.environment} ECS tasks"
  policy = data.aws_iam_policy_document.maskhub_ecs_tasks_access.json
}
