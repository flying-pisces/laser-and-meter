from maskhub import models
from maskhub.delete import delete_object
from maskhub.lambdas import lambda_background_job


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    id_key = next(k for k in message_body if "_id" in k)
    obj_id = message_body[id_key]
    obj = models.lookup(message_body["target_model"]).query.get(obj_id)
    delete_object(obj, job_id=job_id)
