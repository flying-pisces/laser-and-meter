data aws_s3_bucket maskhub_storage {
  bucket = var.s3_bucket_name
}

data aws_elb_service_account main  {}
data aws_caller_identity current {}

resource aws_s3_bucket_acl maskhub_storage {
  bucket = data.aws_s3_bucket.maskhub_storage.id
  acl    = "private"
}

resource aws_s3_bucket_versioning maskhub_storage {
  bucket = data.aws_s3_bucket.maskhub_storage.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource aws_s3_bucket_server_side_encryption_configuration maskhub_storage {
  bucket = data.aws_s3_bucket.maskhub_storage.bucket

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
  }
}

resource aws_s3_bucket_lifecycle_configuration maskhub_storage {
  bucket = data.aws_s3_bucket.maskhub_storage.id
  
  rule {
    id = "StandardToIntelligent14_NonCurrentToGlacier7"
    status = "Enabled"
  
    transition {
      storage_class = "INTELLIGENT_TIERING"
    }
  
    noncurrent_version_transition {
      noncurrent_days = 7
      storage_class = "GLACIER"
    }
  }
}

resource aws_s3_bucket alb_logs {
  bucket = "maskhub-load-balancer-s3-${var.environment}"
}

resource aws_s3_bucket_acl alb_logs_bucket_acl {
  bucket = aws_s3_bucket.alb_logs.bucket
  acl    = "private"
}

resource "aws_s3_bucket_lifecycle_configuration" "bucket-config" {
  bucket = aws_s3_bucket.alb_logs.bucket

  rule {
    id = "alb_logs"

    expiration {
      days = 7
    }
    status = "Enabled"
  }
}

resource aws_s3_bucket_server_side_encryption_configuration alb_logs {
  bucket = aws_s3_bucket.alb_logs.bucket

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
  }
}

data aws_iam_policy_document allow_load_balancer_write {
  statement {
    principals {
      type        = "AWS"
      identifiers = [data.aws_elb_service_account.main.arn]
    }

    actions = [
      "s3:PutObject"
    ]

    resources = [
      "${aws_s3_bucket.alb_logs.arn}/alb-access-logs/AWSLogs/${data.aws_caller_identity.current.account_id}/*",
      "${aws_s3_bucket.alb_logs.arn}/alb-connection-logs/AWSLogs/${data.aws_caller_identity.current.account_id}/*",
    ]
  }
}

resource aws_s3_bucket_policy elb_log_delivery_access {
  bucket = aws_s3_bucket.alb_logs.id
  policy = data.aws_iam_policy_document.allow_load_balancer_write.json
}
