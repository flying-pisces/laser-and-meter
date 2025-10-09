from maskhub.lambdas import lambda_background_job
from maskhub.entities.measurement.cloud_jobs.gf_ilots_crawler import gf_ilots_uploader


@lambda_background_job(logger_name=__name__)
def event_lambda_handler(message_body, job_id):
    attachment_id = message_body["attachment_id"]
    gf_ilots_uploader(attachment_id, job_id=job_id)
