resource aws_sqs_queue sqs_queue {
  count = var.scheduled_function ? 0: 1
  name = "${var.lambda_function_and_event_trigger_name}-${var.environment}"
  message_retention_seconds = 86400
  visibility_timeout_seconds = 900
  sqs_managed_sse_enabled = true
}
