from maskhub.entities.mask.upload import evaluate_analysis_config
from maskhub.lambdas import lambda_background_job


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    mask_id = message_body["mask_id"]
    user_id = message_body["user_id"]
    evaluate_analysis_config(mask_id, user_id, job_id=job_id)
