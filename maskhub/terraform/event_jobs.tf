module analyze_geometry {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-analyze-geometry"
  lambda_handler = "maskhub.entities.mask.cloud_jobs.analyze_geometry.lambda_handler"
  memory_size = 10240
  timeout = 900
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module analyze_manifest {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-analyze-manifest"
  lambda_handler = "maskhub.entities.mask.cloud_jobs.analyze_manifest.lambda_handler"
  memory_size = 8192
  timeout = 600
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module evaluate_analysis_config {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-evaluate-analysis-config"
  lambda_handler = "maskhub.entities.mask.cloud_jobs.evaluate_analysis_config.lambda_handler"
  memory_size = 4096
  timeout = 600
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}


module calculate_measurement_heuristics {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-calculate-measurement-heuristics"
  lambda_handler = "maskhub.lambdas.heuristics.calculate_measurement_heuristics.lambda_handler"
  memory_size = 2048
  timeout = 180
  maximum_retry_attempts = 2

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module calculate_run_heuristics {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-calculate-run-heuristics"
  lambda_handler = "maskhub.lambdas.heuristics.calculate_run_heuristics.lambda_handler"
  memory_size = 1024
  timeout = 120
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module delete_object {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-delete-object"
  lambda_handler = "maskhub.lambdas.app_storage.delete_object.lambda_handler"
  memory_size = 10240
  timeout = 900
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module dummy_job {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-dummy-job"
  lambda_handler = "maskhub.lambdas.app_storage.dummy_job.lambda_handler"
  memory_size = 512
  timeout = 60
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module evaluate_analysis_function_auto {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-evaluate-analysis-function-auto"
  lambda_handler = "maskhub.lambdas.analysis.evaluate_analysis_function.lambda_handler"
  memory_size = 7168
  timeout = 900
  maximum_retry_attempts = 0
  reserved_concurrent_executions = 1000

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module evaluate_analysis_function {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-evaluate-analysis-function"
  lambda_handler = "maskhub.lambdas.analysis.evaluate_analysis_function.lambda_handler"
  memory_size = 7168
  timeout = 900
  maximum_retry_attempts = 0
  reserved_concurrent_executions = 1000

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module generate_request_runfile {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-generate-request-runfile"
  lambda_handler = "maskhub.entities.test_request.cloud_jobs.generate_request_runfile.lambda_handler"
  memory_size = 5120
  timeout = 900
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module make_thumbnail {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-make-thumbnail"
  lambda_handler = "maskhub.entities.mask.cloud_jobs.make_thumbnail.lambda_handler"
  memory_size = 2048
  timeout = 600
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module process_metrology_data_image {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-process-metrology-data-image"
  lambda_handler = "maskhub.lambdas.app_storage.process_metrology_data_image.lambda_handler"
  memory_size = 2048
  timeout = 300
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}


module render_measurement_thumbnail {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-render-measurement-thumbnail"
  lambda_handler = "maskhub.entities.measurement.cloud_jobs.render_measurement_thumbnail.lambda_handler"
  memory_size = 10240
  timeout = 900
  maximum_retry_attempts = 2

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module refresh_dataset_measurements {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-refresh-dataset-measurements"
  lambda_handler = "maskhub.entities.data_set.cloud_jobs.refresh_dataset_measurements.lambda_handler"
  memory_size = 4096
  timeout = 900
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module gf_ilots_ingester {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-gf-ilots-ingester"
  lambda_handler = "maskhub.entities.measurement.cloud_jobs.gf_ilots_crawler.event_lambda_handler"
  memory_size = 2048
  ephemeral_storage_size = 10240
  timeout = 900
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module gf_ilots_uploader {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-gf-ilots-uploader"
  lambda_handler = "maskhub.entities.measurement.cloud_jobs.gf_ilots_uploader.event_lambda_handler"
  memory_size = 3192
  ephemeral_storage_size = 1024
  timeout = 900
  maximum_retry_attempts = 0

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module add_measurement_to_dataset_and_trigger_da2 {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-add-measurement-to-dataset-and-trigger-da2"
  lambda_handler = "maskhub.entities.measurement.cloud_jobs.add_measurement_to_dataset_and_trigger_da2.lambda_handler"
  memory_size = 6144
  ephemeral_storage_size = 6144
  timeout = 300
  maximum_retry_attempts = 2
  reserved_concurrent_executions = 1000

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module match_specs_and_bin_results_job {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-match-specs-and-bin-results-job"
  lambda_handler = "maskhub.lambdas.specs.match_specs_and_bin_results_job.lambda_handler"
  memory_size = 2048
  timeout = 180
  maximum_retry_attempts = 2

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}

module bulk_match_specs_and_bin_results {
  source = "./jobs"

  # Lambda creation values
  lambda_function_and_event_trigger_name = "maskhub-bulk-match-specs-and-bin-results"
  lambda_handler = "maskhub.lambdas.specs.bulk_match_specs_and_bin_results.lambda_handler"
  memory_size = 2048
  timeout = 180
  maximum_retry_attempts = 2

  # Shared values
  lambda_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  s3_bucket_name = var.s3_bucket_name
  environment = var.environment
  tag = var.tag
}
