import ujson
from maskhub import models, storage
from maskhub.core.aws import download_from_s3
from maskhub.entities.measurement.paths import get_measurement_filepath


def get_measurement_data(measurement: models.Measurement):
    if measurement.format == "json":
        data_stream = storage.get_measurement_file_data(measurement.filename)
        try:
            data_dict = ujson.load(data_stream)
        except ujson.JSONDecodeError:
            return None
        return data_dict["data"]
    elif measurement.format == "parquet":
        return get_measurement_filepath(measurement.filename)

    return None


def get_raw_measurement_data_from_s3(measurement: models.Measurement):
    """Gets raw JSON data from S3 without parsing"""
    return download_from_s3(measurement.filename)
