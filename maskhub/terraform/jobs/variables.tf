variable lambda_security_group_id {
  description = "ID of the AWS Lambda security group defined in the root module"
  type = string
}

# Shared variables with root module
variable "s3_bucket_name" {
  type = string
  description = "S3 bucket which stores runfiles, gds, measurements, etc."
}

variable "tag" {
  description = "Image tag to use for lambda functions"
  type = string
}

variable "environment" {
  type = string
}

# Lambda creation variables
variable lambda_function_and_event_trigger_name {
    description = "The name of the Lambda function and its corresponding SQS queue"
    type = string
}

variable lambda_handler {
    description = "Function entrypoint in MaskHub codebase"
    type = string
}

variable memory_size {
    description = "Amount of memory in MB the Lambda Function can use at runtime"
    type = number
}

variable ephemeral_storage_size {
    description = "Amount of ephemeral storage in MB the Lambda Function can use at runtime"
    type = number
    default = 512
}

variable timeout {
    description = "Amount of time the Lambda Function has to run in seconds"
    type = number
}

variable maximum_retry_attempts {
    description = "Amount of times the Lambda function tries to run after failure"
    type = number
}

variable reserved_concurrent_executions {
  description = "Amount of reserved concurrent executions for function"
  type = number
  default = -1
}

variable provisioned_concurrent_executions {
  description = "Amount of provisioned concurrency to reserve for function"
  type = number
  default = 0
}

variable scheduled_function {
  description = "Whether the lambda function should be scheduled"
  type = bool
  default = false
}

variable schedule_expression {
  description = "Scheduled expression for lambda function"
  type = string
  default = ""
}
