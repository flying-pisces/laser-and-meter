module delete_old_cloud_jobs {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-delete-old-cloud-jobs"
  lambda_handler = "maskhub.lambdas.scheduled.delete_old_cloud_jobs.lambda_handler"
  scheduled_function = true
  schedule_expression = "cron(0 17 ? * SUN *)"
  memory_size = 1024
  timeout = 120
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module create_wafer_settings_denorm_views {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-create-wafer-settings-denorm-views"
  lambda_handler = "maskhub.lambdas.scheduled.create_wafer_settings_denorm_views.lambda_handler"
  scheduled_function = true
  schedule_expression = "rate(1 day)"
  memory_size = 1024
  timeout = 300
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module auto_complete_test_requests {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-auto-complete-test-requests"
  lambda_handler = "maskhub.entities.test_request.cloud_jobs.auto_complete_test_requests.lambda_handler"
  scheduled_function = true
  schedule_expression = "rate(30 minutes)"
  memory_size = 4096
  timeout = 600
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module trigger_die_run_device_group_analyses {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-trigger-die-run-device-group-analyses"
  lambda_handler = "maskhub.entities.analysis.cloud_jobs.trigger_die_run_device_group_analyses.lambda_handler"
  scheduled_function = true
  schedule_expression = "rate(2 hours)"
  memory_size = 1024
  timeout = 900
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module auto_link_metrology_data {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-auto-link-metrology-data"
  lambda_handler = "maskhub.entities.metrology_data.cloud_jobs.auto_link_metrology_data.lambda_handler"
  scheduled_function = true
  schedule_expression = "rate(1 day)"
  memory_size = 8192
  timeout = 300
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module update_subassemblies {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-update-subassemblies"
  lambda_handler = "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.lambda_handler"
  scheduled_function = true
  schedule_expression = "cron(0 1/2 * * ? *)"
  memory_size = 1024
  timeout = 300
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module trigger_optpkg_analyses {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-trigger-optpkg-analyses"
  lambda_handler = "maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses.lambda_handler"
  scheduled_function = true
  schedule_expression = "rate(15 minutes)"
  memory_size = 2048
  timeout = 300
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module gf_ilots_crawler {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-gf-ilots-crawler"
  lambda_handler = "maskhub.entities.measurement.cloud_jobs.gf_ilots_crawler.lambda_handler"
  scheduled_function = true
  schedule_expression = "rate(1 hour)"
  memory_size = 1024
  timeout = 300
  maximum_retry_attempts = 0
  count = var.environment == "production" ? 1 : 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module update_test_methods {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-update-test-methods"
  lambda_handler = "maskhub.entities.test_method.cloud_jobs.update_test_methods.lambda_handler"
  scheduled_function = true
  schedule_expression = "cron(0 0 * * ? *)"
  memory_size = 1024
  timeout = 300
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module update_chips_sync_mes {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-update-chips-sync-mes"
  lambda_handler = "maskhub.entities.chip.cloud_jobs.update_chips_sync_mes.lambda_handler"
  scheduled_function = true
  schedule_expression = "rate(1 hour)"
  memory_size = 1024
  timeout = 300
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module populate_dies {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-populate-dies"
  lambda_handler = "maskhub.entities.wafer_receive_request.cloud_jobs.populate_dies.lambda_handler"
  scheduled_function = true
  schedule_expression = "rate(1 hour)"
  memory_size = 4096
  timeout = 600
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}
