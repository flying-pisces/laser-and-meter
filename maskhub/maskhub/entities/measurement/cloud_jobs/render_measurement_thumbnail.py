from maskhub.lambdas import lambda_background_job
from maskhub.entities.measurement.thumbnail import render_measurement_thumbnail


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    measurement_id = message_body["measurement_id"]
    render_measurement_thumbnail(measurement_id=measurement_id, job_id=job_id)
