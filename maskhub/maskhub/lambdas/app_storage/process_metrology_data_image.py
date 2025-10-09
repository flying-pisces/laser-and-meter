from maskhub.lambdas import lambda_background_job
from maskhub.entities.metrology_request.metrology_data import process_metrology_data_image


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    metrology_data_id = message_body["metrology_data_id"]
    input_filename = message_body["input_filename"]

    process_metrology_data_image(metrology_data_id, input_filename, job_id)
