import chardet
import io
import json

from PIL import Image

from maskhub import jobs, models
from maskhub.core.api.v2.utils import json_string_no_nan
from maskhub.core.frontend.filters import IMAGE_FORMATS
from maskhub.entities.metrology_request.s3 import get_metrology_data_file_contents
from maskhub.storage import (
    store_metrology_data_json,
    store_metrology_data_jpg,
    get_metrology_data_jpg_filename,
)


class MetrologyDataParsingException(Exception):
    pass


def _get_file_extension(filename):
    return filename.split(".")[-1]


def is_image_file(filename):
    extension = _get_file_extension(filename)
    return extension.upper() in IMAGE_FORMATS


def is_json(filename):
    extension = _get_file_extension(filename)
    return extension.upper() == "JSON"


def _convert_image_to_jpeg(metrology_data_id, input_filename):
    input_content = get_metrology_data_file_contents(input_filename)
    img = Image.open(input_content).convert("RGB")
    output_content = io.BytesIO()
    img.save(output_content, format="JPEG")
    output_content.seek(0)

    output_filename = get_metrology_data_jpg_filename(metrology_data_id)
    return output_filename, output_content


def process_metrology_data_json(
    input_filename, metrology_data_id, job_id=None
):
    jobs.set_progress(0, "Loading model", job_id)
    metro_data = models.MetrologyData.query.get(metrology_data_id)
    if metro_data is None:
        raise MetrologyDataParsingException(
            f"Invalid MetrologyData.id: {metrology_data_id}"
        )

    jobs.set_progress(40, "Adding JSON to model", job_id)
    bin_data = get_metrology_data_file_contents(input_filename).read()
    encoding_dict = chardet.detect(bin_data)
    metro_data.data = json_string_no_nan(
        bin_data.decode(encoding_dict['encoding'])
    )

    jobs.set_progress(60, "Storing JSON", job_id)
    store_metrology_data_json(
        metro_data.id, io.BytesIO(json.dumps(metro_data.data, indent=2).encode())
    )
    models.db.session.add(metro_data)
    models.db.session.commit()

    jobs.set_progress(100, "Complete!", job_id)


def process_metrology_data_image(metrology_data_id, input_filename, job_id=None):
    jobs.set_progress(0, "Converting image to jpeg!", job_id)
    jpeg_filename, content = _convert_image_to_jpeg(metrology_data_id, input_filename)

    jobs.set_progress(50, "Saving to TMDB!", job_id)
    store_metrology_data_jpg(metrology_data_id, content)

    jobs.set_progress(100, "Complete!", job_id)


def trigger_measurement_data_parsing(metrology_data: models.MetrologyData):
    if is_image_file(metrology_data.filename):
        _trigger_measurement_data_image_processing(metrology_data)
        return
    if is_json(metrology_data.filename):
        _trigger_measurement_data_json_parsing(metrology_data)
        return


def _trigger_measurement_data_image_processing(metrology_data: models.MetrologyData):
    input_filename = metrology_data.filename
    metrology_data_id = metrology_data.id
    job_type = models.CloudJobType.storage.value
    name = (
        f"Triggered function to parse file {input_filename} into a JPEG for MetrologyData # {metrology_data_id}"
    )
    message_body = dict(
        metrology_data_id=metrology_data_id,
        input_filename=input_filename,
        #
        job_type=job_type,
        target_model=models.MetrologyData.model_name,
    )

    return jobs.enqueue_or_trigger(
        function=process_metrology_data_image,
        name=name,
        message_body=message_body,
    )


def _trigger_measurement_data_json_parsing(metrology_data: models.MetrologyData):
    input_filename = metrology_data.filename
    metrology_data_id = metrology_data.id
    job_type = models.CloudJobType.storage.value
    name = f"Triggered function to read {input_filename} for MetrologyData # {metrology_data_id}"
    message_body = dict(
        input_filename=input_filename,
        metrology_data_id=metrology_data_id,
        #
        job_type=job_type,
        target_model=models.MetrologyData.model_name,
    )

    return jobs.enqueue_or_trigger(
        function=process_metrology_data_json,
        name=name,
        message_body=message_body,
    )
