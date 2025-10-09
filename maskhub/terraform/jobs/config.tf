# Importing role and subnets
data aws_iam_role maskhub_lambda_role {
  name = "maskhub-lambda-role-${var.environment}"
}

data aws_subnet private_main_2a {
  tags = {
    Name = "private_main-2a"
  }
}

data aws_subnet private_main_2b {
  tags = {
    Name = "private_main-2b"
  }
}

# Lambda function with shared role and image
resource aws_lambda_function lambda_function {
  function_name = "${var.lambda_function_and_event_trigger_name}-${var.environment}"
  package_type = "Image"
  memory_size = var.memory_size
  ephemeral_storage {
    size = var.ephemeral_storage_size
  }
  timeout = var.timeout
  role = data.aws_iam_role.maskhub_lambda_role.arn
  image_uri = "386907340246.dkr.ecr.us-west-2.amazonaws.com/maskhub:${var.tag}"
  image_config {
    entry_point = ["python", "-m", "awslambdaric"]
    working_directory = "/app"
    command = [var.lambda_handler]
  }
  reserved_concurrent_executions = var.reserved_concurrent_executions
  environment {
    variables = {
      MASKHUB_ENVIRONMENT = var.environment
    }
  }
  vpc_config {
    subnet_ids = [
      data.aws_subnet.private_main_2a.id,
      data.aws_subnet.private_main_2b.id,
    ]
    security_group_ids = [var.lambda_security_group_id]
  }
}

# Event source from SQS
resource aws_lambda_event_source_mapping event_source_mapping {
  count = var.scheduled_function ? 0: 1
  event_source_arn = aws_sqs_queue.sqs_queue[0].arn
  enabled = true
  function_name = aws_lambda_function.lambda_function.function_name
  batch_size = 1
}

# Cloudwatch event rule association
resource aws_cloudwatch_event_target lambda_schedule_target {
    count = var.scheduled_function ? 1: 0
    rule = "${var.lambda_function_and_event_trigger_name}-${var.environment}"
    arn = aws_lambda_function.lambda_function.arn
}

# Permission to trigger lambda
resource aws_lambda_permission cloudwatch_call_lambda {
    count = var.scheduled_function ? 1: 0
    statement_id = "AllowExecutionFromCloudWatch"
    action = "lambda:InvokeFunction"
    function_name = aws_lambda_function.lambda_function.function_name
    principal = "events.amazonaws.com"
    source_arn = aws_cloudwatch_event_rule.event_rule_schedule[0].arn
}

# Invocation configuration
resource aws_lambda_function_event_invoke_config lambda_function_event_invoke_config {
  function_name = aws_lambda_function.lambda_function.function_name
  maximum_event_age_in_seconds = 300
  maximum_retry_attempts = var.maximum_retry_attempts
}

# Set provisionsed concurrency for those functions that have it enabled
resource aws_lambda_provisioned_concurrency_config provisioned_concurrency_config {
  count = var.provisioned_concurrent_executions > 0 ? 1 : 0
  function_name = aws_lambda_function.lambda_function.function_name
  provisioned_concurrent_executions = var.provisioned_concurrent_executions
  qualifier = aws_lambda_function.lambda_function.version
}
