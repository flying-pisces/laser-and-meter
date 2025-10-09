from maskhub.entities.test_request.frontend import generate_request_runfile
from maskhub.lambdas import lambda_background_job


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    testrequest_id = message_body["testrequest_id"]
    generate_request_runfile(testrequest_id, job_id=job_id)
