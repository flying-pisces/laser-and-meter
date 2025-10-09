resource aws_iam_role maskhub_lambda_role {
  name = "maskhub-lambda-role-${var.environment}"
  permissions_boundary = "arn:aws:iam::386907340246:policy/maskhub-ci-delegated-boundary"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })
  description = "An IAM role for all lambda functions defined within MaskHub's ${var.environment} environment."
}

resource aws_iam_role_policy_attachment maskhub_lambda_secrets {
  role       = aws_iam_role.maskhub_lambda_role.name
  policy_arn = aws_iam_policy.maskhub_secret_access.arn
}

resource aws_iam_role_policy_attachment maskhub_lambda_ecr {
  role       = aws_iam_role.maskhub_lambda_role.name
  policy_arn = aws_iam_policy.maskhub_ecr_access.arn
}

resource aws_iam_role_policy_attachment maskhub_lambda_sqs {
  role       = aws_iam_role.maskhub_lambda_role.name
  policy_arn = aws_iam_policy.maskhub_sqs_access.arn
}

resource aws_iam_role_policy_attachment maskhub_lambda_s3 {
  role       = aws_iam_role.maskhub_lambda_role.name
  policy_arn = aws_iam_policy.maskhub_s3_buckets_access.arn
}

resource aws_iam_role_policy_attachment maskhub_lambda_elasticache {
  role       = aws_iam_role.maskhub_lambda_role.name
  policy_arn = aws_iam_policy.maskhub_elasticache_access.arn
}

# Import VPC execution role
data aws_iam_policy maskhub_lambda_vpc_logs {
  arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

# Attach VPC execution role
resource aws_iam_role_policy_attachment maskhub_lambda_vpc_logs {
  role       = aws_iam_role.maskhub_lambda_role.name
  policy_arn = data.aws_iam_policy.maskhub_lambda_vpc_logs.arn
}
