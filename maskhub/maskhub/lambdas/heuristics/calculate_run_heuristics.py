from maskhub.heuristics import calculate_run_heuristics
from maskhub.lambdas import lambda_background_job


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    run_id = message_body["run_id"]
    calculate_run_heuristics(run_id, job_id=job_id)
