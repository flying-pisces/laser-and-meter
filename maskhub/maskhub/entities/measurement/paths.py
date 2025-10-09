import uuid
from flask import current_app
from maskhub import models
from maskhub.core.aws import should_store_in_s3
from pathlib import Path
from typing import Union


def generate_measurement_path(measurement: models.Measurement):
    """Construct a S3 key based on measurement attributes"""
    path_data = [
        f"{measurement.device.cell.mask.name if measurement.device else 'NONE'}",
        f"wafer={'NONE'}",
        f"die={measurement.die_id or 'NONE'}",
        f"device_id={measurement.device_id or 'NONE'}",
        f"subassembly_id={measurement.subassembly_id or 'NONE'}",
        f"optical_path_id={measurement.optical_path_id or 'NONE'}",
        f"measid={measurement.id}",
        f"{str(uuid.uuid1())}.{measurement.format}",
    ]

    return "/".join(path_data)


def get_download_filename(measurement: models.Measurement):
    ext = measurement.format
    if not ext.startswith("."):
        ext = "." + ext
    return f"measurement_{measurement.id}{ext}"


def get_measurement_filepath(filepath: str) -> Union[str, Path]:
    if should_store_in_s3(current_app.config["STORAGE"]):
        return f'{current_app.config["STORAGE"]}/{filepath}'
    else:
        return Path(f'{current_app.config["STORAGE"]}/{filepath}')
