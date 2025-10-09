import io
import json
import pandas as pd
import uuid
from json.decoder import JSONDecodeError
from flask import request, Response, send_file
from maskhub import models
from maskhub.core.frontend.filters import is_image_format
from maskhub.storage import delete_file, get_file, store_file
from pathlib import Path
from PIL import Image
from typing import Optional


# Disables the pixel limit imposed by Pillow to prevent decompression bomb attacks.
# Safe, as attachments have size limits and uploads are trusted.
Image.MAX_IMAGE_PIXELS = None
RESIZE_TO_RESOLUTION = (500, 500)


def attempt_to_load_csv_data(attachment: models.Attachment) -> dict:
    if attachment.extension == ".csv":
        file_contents = get_attachment_file(attachment.path)
        try:
            return dict(csv_data=pd.read_csv(file_contents))
        except Exception:
            return dict(csv_data=None)
    return dict()


def attempt_to_load_json_data(attachment: models.Attachment) -> dict:
    if attachment.extension == ".json":
        file_contents = get_attachment_file(attachment.path)
        try:
            return dict(json_data=json.loads(file_contents.read()))
        except JSONDecodeError:
            return dict(json_data=None)
    return dict()


def convert_image_to_jpeg(image_content: io.BytesIO, resize=False) -> io.BytesIO:
    img = Image.open(image_content)
    if resize:
        img.thumbnail(RESIZE_TO_RESOLUTION, Image.Resampling.LANCZOS)
    img = img.convert("RGB")
    output_content = io.BytesIO()
    img.save(output_content, format="JPEG")
    output_content.seek(0)
    return output_content


def delete_attachment_file(attachment: models.Attachment):
    if is_image_format(Path(attachment.path).suffix):
        thumbnail_path = get_attachment_image_thumbnail_filepath(attachment.path)
        delete_file(thumbnail_path)
    delete_file(attachment.path)


def get_attachment_file(filepath: str):
    return get_file(filepath)


def get_attachment_filename(target_model_name: str, target_model_id: int, extension: str) -> str:
    return f"attachments/{target_model_name}/{target_model_id}/{str(uuid.uuid4())}{extension}"


def get_attachment_image_thumbnail_filepath(filepath: str) -> str:
    path = Path(filepath)
    filename = path.stem
    return str(path.parent / f"{filename}_thumbnail.jpeg")


def get_image(attachment_id: int) -> Optional[Response]:
    attachment = models.Attachment.query.get_or_404(attachment_id)
    if is_image_format(attachment.extension):
        if request.args.get("thumbnail"):
            return _get_resized_thumbnail_attachment_image(attachment_id)
        else:
            return _get_full_resolution_attachment_image(attachment_id)


def store_attachment_file(filepath: str, content: io.BytesIO) -> None:
    if is_image_format(Path(filepath).suffix):
        resized_jpeg_content = convert_image_to_jpeg(content, resize=True)
        store_file(get_attachment_image_thumbnail_filepath(filepath), resized_jpeg_content)
        content.seek(0)

    return store_file(filepath, content)


def _get_full_resolution_attachment_image(attachment_id: int) -> Optional[Response]:
    attachment = models.Attachment.query.get_or_404(attachment_id)
    if is_image_format(attachment.extension):
        image_content = get_attachment_file(attachment.path)
        return send_file(
            convert_image_to_jpeg(image_content, resize=False),
            as_attachment=False,
            mimetype="image/jpeg",
        )


def _get_resized_thumbnail_attachment_image(attachment_id: int):
    attachment = models.Attachment.query.get_or_404(attachment_id)
    if is_image_format(attachment.extension):
        thumbnail_image_path = get_attachment_image_thumbnail_filepath(attachment.path)
        if thumbnail_image_path:
            return send_file(
                get_attachment_file(thumbnail_image_path),
                as_attachment=False,
                mimetype="image/jpeg",
            )
