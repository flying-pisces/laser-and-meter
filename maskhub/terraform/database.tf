resource aws_kms_key maskhub_db_instance_cmk {
  description = "Customer-managed key that encrypts the ${var.db_instance_name} RDS instance."
  key_usage = "ENCRYPT_DECRYPT"
  customer_master_key_spec = "SYMMETRIC_DEFAULT"
  policy = jsonencode({
    Version = "2012-10-17",
    Id      = "key-default-maskhub-${var.environment}",
    Statement = [
      {
        Sid       = "EnableIAMUserPermissions",
        Effect    = "Allow",
        Principal = {
          "AWS": [
            "arn:aws:iam::386907340246:root",
            "arn:aws:iam::386907340246:user/maskhub-ci"
          ]
        },
        Action    = "kms:*",
        Resource  = "*"
      },
      {
        Sid       = "AllowBackupAccountAccess",
        Effect    = "Allow",
        Principal = {
          AWS = "arn:aws:iam::024848455671:root"
        },
        Action    = [
          "kms:Decrypt",
          "kms:DescribeKey",
          "kms:GenerateDataKey",
          "kms:CreateGrant",
          "kms:ReEncrypt*",
        ],
        Resource = "*"
      },
      {
        Sid       = "AllowAWSBackupServiceAccess",
        Effect    = "Allow",
        Principal = {
          Service = "backup.amazonaws.com"
        },
        Action    = [
          "kms:Encrypt",
          "kms:Decrypt",
          "kms:GenerateDataKey",
          "kms:DescribeKey"
        ],
        Resource = "*"
      }
    ]
  })
}

resource aws_kms_alias maskhub_db_instance_cmk_alias {
  name = "alias/${var.db_instance_name}-cmk"
  target_key_id = aws_kms_key.maskhub_db_instance_cmk.id
}

resource aws_iam_role maskhub_rds_monitoring_role {
  name = "maskhub-rds-monitoring-role-${var.environment}"
  permissions_boundary = "arn:aws:iam::386907340246:policy/maskhub-ci-delegated-boundary"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "monitoring.rds.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })
  description = "An IAM role for monitoring the RDS instance within MaskHub's ${var.environment} environment."
}

resource aws_iam_policy_attachment maskhub_enhanced_monitoring_policy {
  name       = "maskhub_enhanced_monitoring_policy"
  roles      = [aws_iam_role.maskhub_rds_monitoring_role.name]
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole"
}

resource aws_db_parameter_group maskhub_instance_parameter_group {
  name = "maskhub-${var.environment}-parameter-group"
  family = "postgres16"

  parameter {
    name = "max_connections"
    value = "5000"
    apply_method = "pending-reboot"
  }

    parameter {
    name = "track_activity_query_size"
    value = "16384"
    apply_method = "pending-reboot"
  }

  parameter {
    name = "rds.force_ssl"
    value = "0"
    apply_method = "pending-reboot"
  }

  parameter {
    name = "rds.logical_replication"
    value = "1"
    apply_method = "pending-reboot"
  }

  parameter {
    name = "max_replication_slots"
    value = "20"
    apply_method = "pending-reboot"
  }

}

resource aws_db_instance maskhub_db {
  identifier = var.db_instance_name
  engine = "postgres"
  instance_class = var.db_instance_class
  multi_az = var.db_multi_az
  ca_cert_identifier = "rds-ca-rsa2048-g1"

  availability_zone = var.db_availability_zone
  engine_version = var.db_engine_version
  parameter_group_name = aws_db_parameter_group.maskhub_instance_parameter_group.name

  allocated_storage = var.db_allocated_storage
  max_allocated_storage = var.db_max_allocated_storage
  monitoring_interval = 60
  monitoring_role_arn = aws_iam_role.maskhub_rds_monitoring_role.arn
  db_subnet_group_name = "default"
  storage_type = "gp3"

  storage_encrypted = true
  skip_final_snapshot = true
  copy_tags_to_snapshot = true
  performance_insights_enabled = true
  apply_immediately = true

  backup_retention_period = var.db_backup_retention_period

  deletion_protection = true
  lifecycle {
    prevent_destroy = true
    ignore_changes = [
      # Ignore changes to availability_zone since it is multi_az and failovers can happen when backing up or rebooting
      availability_zone
    ]
  }
  tags = {
    backup-enabled = true
  }
}