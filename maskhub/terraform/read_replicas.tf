# Add delay values to not conflict with recovery when pulling data
resource aws_db_parameter_group read_replica_parameter_group {
    count = var.db_replicas_count > 0 ? 1 : 0
    name = "maskhub-read-replica-parameter-group"
    family = "postgres16"

    parameter {
      name = "max_standby_archive_delay"
      value = "600000"
    }
    parameter {
      name = "max_standby_streaming_delay"
      value = "600000"
    }
    parameter {
      name = "hot_standby_feedback"
      value = "on"
    }

    parameter {
      name = "rds.force_ssl"
      value = "0"
      apply_method = "pending-reboot"
    }
}

# Create read-only replicas if in production environment
resource aws_db_instance maskhub_db_replicas {
  count = var.db_replicas_count

  identifier = "${var.db_instance_name}-replica-${count.index+1}"
  instance_class = var.db_replica_instance_class
  multi_az = false

  availability_zone = var.db_availability_zone
  parameter_group_name = aws_db_parameter_group.read_replica_parameter_group[0].name

  max_allocated_storage = var.db_max_allocated_storage
  storage_type = "gp3"
  skip_final_snapshot = true
  storage_encrypted = true

  replicate_source_db = aws_db_instance.maskhub_db.identifier

  deletion_protection = true
  lifecycle {
    prevent_destroy = true
    ignore_changes = [
      # Ignore changes to availability_zone since source DB is multi_az and failovers can happen when backing up or rebooting
      availability_zone
    ]
  }
}

# Route replicas to friendly domain name with equal weighting distribution
resource aws_route53_record read_replicas_record {
  set_identifier = "maskhub-replica-${count.index+1}-record"
  count = var.db_replicas_count
  zone_id = data.aws_route53_zone.primary.zone_id
  name = "read.maskhub.psiquantum.com"
  type = "CNAME"
  ttl = "300"
  
  records = [aws_db_instance.maskhub_db_replicas[count.index].address]
  
  weighted_routing_policy {
    weight = 20
  }
}

# Route replicas to legacy domain name with equal weighting distribution
resource aws_route53_record read_replicas_record_legacy_url {
  set_identifier = "maskhub-replica-${count.index+1}-legacy-record"
  count = var.db_replicas_count
  zone_id = data.aws_route53_zone.lan_zone.zone_id
  name = "sql.maskhub.psiquantum.lan"
  type = "CNAME"
  ttl = "300"
  
  records = [aws_db_instance.maskhub_db_replicas[count.index].address]
  
  weighted_routing_policy {
    weight = 20
  }
}