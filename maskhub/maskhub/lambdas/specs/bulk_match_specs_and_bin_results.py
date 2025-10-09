from maskhub.entities.spec import bulk_match_specs_and_bin_results
from maskhub.lambdas import lambda_background_job


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    analyses = message_body["analyses"]
    bulk_match_specs_and_bin_results(analyses, job_id=job_id)
