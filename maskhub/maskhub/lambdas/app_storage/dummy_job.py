from maskhub.jobs import dummy_job
from maskhub.lambdas import lambda_background_job


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    unique_id = message_body["unique_id"]
    dummy_job(unique_id, job_id=job_id)
