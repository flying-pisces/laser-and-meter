from maskhub.heuristics import calculate_measurement_heuristics
from maskhub.lambdas import lambda_background_job


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    measurement_id = message_body["measurement_id"]
    calculate_measurement_heuristics(measurement_id, job_id=job_id)
