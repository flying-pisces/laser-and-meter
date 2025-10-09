resource aws_cloudwatch_event_rule event_rule_schedule {
    count = var.scheduled_function ? 1: 0
    name = "${var.lambda_function_and_event_trigger_name}-${var.environment}"
    schedule_expression = "${var.schedule_expression}"
}
