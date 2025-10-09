from maskhub.lambdas import lambda_background_job
from maskhub.entities.measurement.process import add_measurement_to_dataset_and_trigger_da2


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    measurement_id = message_body["measurement_id"]
    add_measurement_to_dataset_and_trigger_da2(measurement_id=measurement_id, job_id=job_id)
