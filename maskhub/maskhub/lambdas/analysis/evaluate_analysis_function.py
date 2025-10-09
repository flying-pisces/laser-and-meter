from maskhub.lambdas import lambda_background_job
from maskhub.analysis_functions import evaluate_analysis_function


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    function = message_body["function_name"]
    target_model = message_body["target_model"]
    parameters = message_body["parameters"]

    evaluate_analysis_function(function, target_model, parameters, job_id)
