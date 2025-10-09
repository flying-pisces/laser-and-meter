import io
from pathlib import Path
from botocore.exceptions import ClientError

import zipfile
from flask import current_app
from openpyxl.reader.excel import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from maskhub.excel import get_byte_stream
from maskhub import models
from maskhub.core.aws import (
    download_from_s3,
    upload_to_s3,
    delete_object_from_s3,
)
from maskhub.core.aws import should_store_in_s3, S3_PREFIX_LENGTH


def get_file(filepath):
    file_storage = current_app.config["STORAGE"]

    if should_store_in_s3(file_storage):
        return download_from_s3(filepath, bucket=file_storage[S3_PREFIX_LENGTH:])

    return Path(file_storage).joinpath(filepath).open("rb")


def store_file(filepath, content):
    file_storage = current_app.config["STORAGE"]

    if should_store_in_s3(file_storage):
        upload_to_s3(
            file_obj=io.BytesIO(content.read()),
            key=filepath,
            bucket=file_storage[S3_PREFIX_LENGTH:],
        )
        return

    local_path = Path(file_storage).joinpath(filepath)
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_bytes(content.read())


def delete_file(filepath):
    file_storage = current_app.config["STORAGE"]
    if should_store_in_s3(file_storage):
        delete_object_from_s3(
            key=filepath,
            bucket=file_storage[S3_PREFIX_LENGTH:],
        )

    local_path = Path(file_storage).joinpath(filepath)
    local_path.unlink(missing_ok=True)


def _get_mask_filepath(mask, basename):
    return f"masks/{mask.id}/{basename}"


def _get_subdie_filepath(subdie, basename):
    return f"subdies/{subdie.id}/{basename}"


def _get_gds_filepath(mask):
    return _get_mask_filepath(mask, "mask.gds")


def get_gds_file(mask):
    filepath = _get_gds_filepath(mask)

    return get_file(filepath)


def store_gds_file(mask, content):
    filepath = _get_gds_filepath(mask)

    return store_file(filepath, content)


def _get_manifest_filepath(mask):
    return _get_mask_filepath(mask, "manifest.xlsx")


def _get_analysis_config_filepath(mask):
    return _get_mask_filepath(mask, "analysis_config.xlsx")


def get_manifest_file(mask):
    filepath = _get_manifest_filepath(mask)

    return get_file(filepath)


def store_manifest_file(mask, content):
    filepath = _get_manifest_filepath(mask)

    return store_file(filepath, content)


def get_analysis_config_file(mask):
    filepath = _get_analysis_config_filepath(mask)

    return get_file(filepath)


def store_analysis_config_file(mask, content):
    filepath = _get_analysis_config_filepath(mask)

    return store_file(filepath, content)


def _get_json_filepath(mask):
    return _get_mask_filepath(mask, "metadata.json")


def get_json_file(mask):
    filepath = _get_json_filepath(mask)

    return get_file(filepath)


def store_json_file(mask, content):
    filepath = _get_json_filepath(mask)

    return store_file(filepath, content)


def _get_runfile_filename(testrequest):
    return f"test_requests/{testrequest.id}/runfile.xlsx"


def get_runfile_bytes(filepath) -> io.BytesIO:
    try:
        stored_data_stream = get_file(filepath)
        seekable_stream = io.BytesIO(stored_data_stream.read())
        workbook = load_workbook(seekable_stream)
        return get_byte_stream(workbook)
    except (InvalidFileException, zipfile.BadZipFile):
        current_app.logger.warning(f"Incompatible openpyxl workbook format from path {filepath}.")
        return get_file(filepath)


def get_request_runfile(testrequest):
    filepath = _get_runfile_filename(testrequest)

    return get_runfile_bytes(filepath)


def store_request_runfile(testrequest, content):
    filepath = _get_runfile_filename(testrequest)

    return store_file(filepath, content)


def _get_wafer_map_filename(testsite):
    return f"testsites/{testsite.id}/wafer_map.png"


def get_wafer_map(testsite):
    filepath = _get_wafer_map_filename(testsite)

    return get_file(filepath)


def store_wafer_map(testsite, content):
    filepath = _get_wafer_map_filename(testsite)

    return store_file(filepath, content)


def _get_run_filename(run):
    return f"runs/{run.id}/runfile.xlsx"


def get_run_file(run):
    filepath = _get_run_filename(run)

    return get_runfile_bytes(filepath)


def store_run_file(run, content):
    filepath = _get_run_filename(run)

    return store_file(filepath, content)


def _get_dataset_experiment_recipe_filename(dataset):
    return f"datasets/{dataset.id}/experiment_recipe.xlsx"


def get_dataset_experiment_recipe_file(dataset):
    filepath = _get_dataset_experiment_recipe_filename(dataset)

    return get_file(filepath)


def store_dataset_experiment_recipe_file(dataset, content):
    filepath = _get_dataset_experiment_recipe_filename(dataset)

    return store_file(filepath, content)


def _get_mask_study_filename(mask):
    return f"masks/{mask.id}/study.json"


def get_mask_study_file(mask):
    filepath = _get_mask_study_filename(mask)

    return get_file(filepath)


def store_mask_study_file(mask, content):
    filepath = _get_mask_study_filename(mask)

    return store_file(filepath, content)


def _get_analysis_filepath(analysis, basename):
    return f"analysis/{analysis.id}/{basename}"


def get_analysis_file(analysis, basename):
    filepath = _get_analysis_filepath(analysis, basename)

    return get_file(filepath)


def store_analysis_file(analysis, basename, content):
    filepath = _get_analysis_filepath(analysis, basename)

    return store_file(filepath, content)


def get_version_file(version: str, form: str):
    filepath = f"versions/{version}/{form}.txt"

    return get_file(filepath)


def _get_metrology_data_json_filename(metrology_data_id):
    return f"metrology_data/{metrology_data_id}/data.json"


def get_metrology_data_json(metrology_data_id):
    filepath = _get_metrology_data_json_filename(metrology_data_id)

    return get_file(filepath)


def store_metrology_data_json(metrology_data_id, content, bucket=None):
    filepath = _get_metrology_data_json_filename(metrology_data_id)

    return store_file(filepath, content)


def get_metrology_data_jpg_filename(metrology_data_id):
    return f"metrology_data/{metrology_data_id}/img_{metrology_data_id}.jpg"


def get_metrology_data_jpg(metrology_data_id):
    filename = get_metrology_data_jpg_filename(metrology_data_id)

    return get_file(filename)


def store_metrology_data_jpg(metrology_data_id, content):
    filename = get_metrology_data_jpg_filename(metrology_data_id)

    return store_file(filename, content)


def _get_measurement_thumbnail_filepath(measurement_id):
    query = models.db.session.query(models.Measurement.type)
    query = query.filter(models.Measurement.id == measurement_id)
    (measurement_type,) = query.one()
    return f"measurement_thumbnails/{measurement_type}/{measurement_id}/thumbnail.png"


def store_measurement_thumbnail(measurement_id, content):
    filename = _get_measurement_thumbnail_filepath(measurement_id)
    return store_file(filename, content)


def get_measurement_thumbnail(measurement_id):
    try:
        return get_file(_get_measurement_thumbnail_filepath(measurement_id))
    except (ClientError, FileNotFoundError):
        return None


def store_measurement_data(filepath, content):
    if should_store_in_s3(current_app.config["STORAGE"]):
        upload_to_s3(content, filepath)
    else:
        return store_file(filepath, content)


def get_measurement_file_data(filepath):
    if should_store_in_s3(current_app.config["STORAGE"]):
        return download_from_s3(filepath)
    else:
        return get_file(filepath)


def _get_runfile_filepath(standardtest, testrunfile):
    return f"standardtests/{standardtest.id}/runfile/{testrunfile.id}/{testrunfile.filename}"


def get_runfile_file(standardtest, testrunfile):
    filepath = _get_runfile_filepath(standardtest, testrunfile)

    return get_file(filepath)


def store_runfile_file(standardtest, testrunfile, content):
    filepath = _get_runfile_filepath(standardtest, testrunfile)

    return store_file(filepath, content)


def delete_runfile_file(standardtest, testrunfile):
    filepath = _get_runfile_filepath(standardtest, testrunfile)

    return delete_file(filepath)
