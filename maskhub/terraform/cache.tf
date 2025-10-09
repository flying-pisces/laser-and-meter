resource aws_elasticache_subnet_group elasticache_sn {
  name = "maskhub-redis-subnet-group-${var.environment}"
  subnet_ids = [
    data.aws_subnet.private_main_2a.id,
    data.aws_subnet.private_main_2b.id,
  ]
}

# Log group
resource aws_cloudwatch_log_group maskhub_redis_elasticache_logs {
  name = "maskhub-redis-logs-${var.environment}"
}

# Redis cluster - need to set auth token separately: https://gitlab.psiquantum.com/hardware/tm/maskhub/-/snippets/120
resource aws_elasticache_replication_group maskhub_redis_elasticache {
    replication_group_id = "maskhub-redis-${var.environment}"
    description = "MaskHub Redis Replication Group"
    node_type = "${var.cache_node_type}"
    engine_version = "7.1"
    num_cache_clusters = var.cache_clusters
    port = 6379
    snapshot_retention_limit = var.cache_snapshot_retention_period
    automatic_failover_enabled = var.cache_automatic_failover
    multi_az_enabled = var.cache_multi_az
    at_rest_encryption_enabled = true
    transit_encryption_enabled = true
    subnet_group_name = aws_elasticache_subnet_group.elasticache_sn.name
    security_group_ids = [
      aws_security_group.maskhub_elasticache_sg.id
    ]
    log_delivery_configuration {
      destination = aws_cloudwatch_log_group.maskhub_redis_elasticache_logs.name
      destination_type = "cloudwatch-logs"
      log_format = "json"
      log_type = "slow-log"
      }
    tags = {
      backup-enabled = true
    }
    apply_immediately = true
}

# DNS resolver
resource aws_route53_record elasticache_record {
  set_identifier = "maskhub-elasticache-record-${var.environment}"
  zone_id = data.aws_route53_zone.primary.zone_id
  name = "${var.environment}_cache.maskhub.psiquantum.com"
  type = "CNAME"
  ttl = "300"
  records = [aws_elasticache_replication_group.maskhub_redis_elasticache.primary_endpoint_address]
  weighted_routing_policy {
    weight = 10
  }
}
