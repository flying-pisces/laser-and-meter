from maskhub.lambdas import lambda_background_job
from maskhub.entities.data_set.frontend import refresh_dataset_measurements


@lambda_background_job(logger_name=__name__)
def lambda_handler(message_body, job_id):
    dataset_id = message_body["dataset_id"]
    device_groups = message_body["device_groups"]
    device_ids = message_body["device_ids"]
    measurement_types = message_body["measurement_types"]
    temperatures = message_body["temperatures"]
    stations = message_body["stations"]
    run_ids = message_body["run_ids"]
    is_por = message_body["is_por"]

    refresh_dataset_measurements(
        dataset_id=dataset_id,
        device_groups=device_groups,
        device_ids=device_ids,
        measurement_types=measurement_types,
        temperatures=temperatures,
        stations=stations,
        run_ids=run_ids,
        is_por=is_por,
        job_id=job_id,
    )
