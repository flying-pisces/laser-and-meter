variable "deploy_image" {
  description = "Should Terraform create the ECR for the deployment image?"
  type = bool
}

variable "db_replicas_count" {
  description = "How many read replicas should the database have?"
  type = number
}

variable "db_replica_instance_class" {
  type = string
}

variable "db_engine_version" {
  type = string
}

variable "tag" {
  description = "Image tag to use for lambda functions"
  type = string
}

variable "environment" {
  type = string
}

variable "s3_bucket_name" {
  type = string
  description = "S3 bucket which stores runfiles, gds, measurements, etc."
}

variable "db_instance_name" {
  type = string
}

variable "db_instance_class" {
  type = string
}

variable "db_availability_zone" {
  type = string
}

variable "db_max_allocated_storage" {
  type = number
}

variable "db_allocated_storage" {
  type = number
}

variable "db_multi_az" {
  type = bool
}

variable "db_backup_retention_period" {
  type = number
}

variable "cache_node_type" {
  type = string
}

variable "cache_clusters" {
  type = number
}

variable "cache_automatic_failover" {
  type = bool
}

variable "cache_multi_az" {
  type = bool
}

variable "cache_snapshot_retention_period" {
  type = string
}

variable "deployment_task_cpu" {
  description = "The amount of CPU to allocate for cluster tasks (in MB)"
  type = number
}

variable "deployment_task_memory" {
  description = "The amount of memory to allocate for cluster tasks (in MB)"
}

variable "deployment_task_workers" {
  description = "The number of workers to allocate for cluster tasks"
  type = number
}

variable "deployment_task_threads_per_worker" {
  description = "The number of threads per worker to allocate for cluster tasks"
  type = number
}

variable "deployment_task_logs_region" {
  description = "AWS region where ECS task logs are stored"
  type = string
}

variable "deployment_service_task_count" {
  description = "Desired number of ECS tasks"
  type = number
}

variable "deployment_service_deployment_max_percent" {
  description = "Maximum number of ECS tasks allowed during deployment, expressed as percent of deployment_service_task_count"
  type = number
}

variable "deployment_service_autoscale" {
  description = "Flag to enable or disable autoscaling of the ecs service"
  type = bool
}

variable "deployment_service_autoscale_avg_memory_target" {
  description = "The target value for memory utilization to maintain in the ECS service when autoscaling is enabled"
  type = number
}

variable "deployment_service_autoscale_avg_cpu_target" {
  description = "The target value for CPU utilization to maintain in the ECS service when autoscaling is enabled"
  type = number
}

variable "deployment_service_autoscale_task_reduction_cooldown" {
  description = "The cooldown period, in seconds, before reducing tasks after a scaling activity in the ECS service"
  type = number
}

variable "deployment_service_autoscale_task_increase_cooldown" {
  description = "The cooldown period, in seconds, before increasing tasks after a scaling activity in the ECS service"
  type = number
}

variable "primary_dns_url" {
  description = "URL to reach and swap the EC2 service running in apache"
  type = string
}

variable "request_shutdown_timeout" {
  description = "The timeout value that applies to both load balancer idle timeout and container stop timeout"
  type        = number
}
