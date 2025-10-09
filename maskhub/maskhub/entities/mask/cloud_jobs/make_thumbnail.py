from maskhub.entities.mask.upload import make_thumbnail
from maskhub.lambdas import lambda_background_job


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    mask_id = message_body["mask_id"]
    make_thumbnail(mask_id, job_id=job_id)
