from flask import current_app, request, abort
from maskhub import models, storage
from maskhub.core import aws
from maskhub.core.aws import should_store_in_s3
from maskhub.entities.measurement.paths import (
    get_measurement_filepath,
    generate_measurement_path,
)

UPLOAD_SIZE_THRESHOLD = 2 * 1024 * 1024 * 1024  # just for sanity, a 2GB limit


def save(measurement):
    models.db.session.add(measurement)
    models.db.session.flush()

    data_file = request.files.get("data") or request.files.get("raw_data")
    if data_file:
        # If there is an update being made, then delete the previous measurement file
        delete_measurement_file(measurement)
        measurement.filename = generate_measurement_path(measurement)
        storage.store_measurement_data(measurement.filename, data_file)
        measurement.size = get_measurement_size(measurement)

        if measurement.size > UPLOAD_SIZE_THRESHOLD:
            current_app.logger.warning(
                f"Measurement upload size exceeded. Deleting stored file {measurement.filename}."
            )
            delete_measurement_file(measurement)
            abort(
                400,
                f"Measurement file size greater than upload threshold of 2GB: {measurement.size}.",
            )

    models.db.session.commit()


def get_measurement_size(measurement):
    if should_store_in_s3(current_app.config.get("STORAGE")):
        return aws.get_size(measurement.filename)
    else:
        measurement_filepath = get_measurement_filepath(measurement.filename)
        return measurement_filepath.stat().st_size


def delete_measurement_file(measurement):
    if measurement.filename:
        if should_store_in_s3(current_app.config.get("STORAGE")):
            aws.delete_object_from_s3(measurement.filename)
        else:
            measurement_filepath = get_measurement_filepath(measurement.filename)
            measurement_filepath.unlink()
