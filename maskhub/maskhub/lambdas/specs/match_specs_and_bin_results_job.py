from maskhub.entities.spec import match_specs_and_bin_results_job
from maskhub.lambdas import lambda_background_job


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    analysis = message_body["analysis"]
    match_specs_and_bin_results_job(analysis, job_id=job_id)
