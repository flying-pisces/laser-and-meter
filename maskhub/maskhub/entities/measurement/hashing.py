import hashlib
import ujson
from flask import current_app
from maskhub import models
from maskhub.core import aws
from pathlib import Path


def measurement_hash(measurement: models.Measurement) -> str:
    excluded_fields = [
        "id",
        "timestamp",
        "type",
        "format",
        "filename",
        "is_bad",
        "is_por",
        "meta",  # hashed separately
        "test_meta",  # hashed separately
        "idempotency_hash",
    ]

    non_json_data = {
        col: getattr(measurement, col)
        for col in measurement.__table__.columns.keys()
        if col not in excluded_fields
    }
    non_json_meta = _encode_dictionary(non_json_data)
    meta = _encode_dictionary(measurement.meta)
    test_meta = _encode_dictionary(measurement.test_meta)
    measurement_hash = hashlib.md5(meta + test_meta + non_json_meta).hexdigest()

    return measurement_hash


def measurement_data_file_hash(filepath: str):
    s3_bucket = current_app.config.get("S3_BUCKET")
    file_storage = current_app.config.get("FILE_STORAGE")

    if s3_bucket:
        return aws.get_etag(filepath, bucket=s3_bucket)

    else:
        contents = Path(file_storage).joinpath(filepath).open("rb")
        return hashlib.md5(contents.read()).hexdigest()


def _encode_dictionary(content_dic: dict) -> str:
    return ujson.dumps(content_dic, sort_keys=True, default=str).encode("utf-8")
