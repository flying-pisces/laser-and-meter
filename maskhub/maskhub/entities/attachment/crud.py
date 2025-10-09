import io
import json
from flask import current_app, flash, redirect, request, send_file, url_for
from pathlib import Path
from sqlalchemy import func
from sqlalchemy.orm.attributes import flag_modified
from typing import Tuple
from werkzeug.exceptions import RequestEntityTooLarge

from maskhub import models
from maskhub.core import aws
from maskhub.core.auth.startup import get_current_user
from maskhub.entities.attachment.parse import delete_attachment_file, get_attachment_file, get_attachment_filename, store_attachment_file
from maskhub.frontend.formats import convert_to_json_compatible


MAX_FILE_UPLOADS = 50


def create_attachments() -> list[models.Attachment]:
    form = request.form
    files = request.files.getlist("files")

    target_model_name = form.get("target_model_name").lower()
    target_model_id = int(form.get("target_model_id"))
    validate_target_model_instance(target_model_name, target_model_id)

    if len(files) > MAX_FILE_UPLOADS:
        raise RequestEntityTooLarge(f"Cannot upload more than {MAX_FILE_UPLOADS} files at a time to a model instance.")

    attachments = []
    for f in files:
        file_contents, extension = _get_file_details(f)
        attachment = add_attachment(
            target_model_name,
            target_model_id,
            file_contents,
            extension,
            attachment_name=form.get("name", Path(f.filename).stem),
            description=form.get("description"),
            meta=form.get("meta"),
        )
        attachments.append(attachment)

    return attachments


def add_attachment(
    target_model_name, target_model_id, file_contents, extension, attachment_name=None, description=None, meta=None, user_id=None
):
    path = get_attachment_filename(target_model_name, target_model_id, extension)

    attachment = models.Attachment(
        name=attachment_name,
        description=description,
        meta=json.loads(convert_to_json_compatible(meta)),
        target_model_name=target_model_name,
        target_model_id=target_model_id,
        extension=extension,
        path=path,
        maskhub_user_id=user_id if user_id else get_current_user().id,
    )
    models.db.session.add(attachment)
    models.db.session.flush()

    store_attachment_file(path, io.BytesIO(file_contents))
    attachment.size = _get_file_size(attachment)
    models.db.session.add(attachment)
    models.db.session.commit()

    return attachment


def edit_attachment(attachment_id: int) -> models.Attachment:
    form = request.form
    files = request.files

    attachment = models.Attachment.query.get_or_404(attachment_id)

    attachment.name = form.get("name") or attachment.name
    attachment.target_model_name = form.get("target_model_name") or attachment.target_model_name
    attachment.target_model_id = form.get("target_model_id") or attachment.target_model_id
    validate_target_model_instance(attachment.target_model_name, attachment.target_model_id)

    if form.get("description"):
        attachment.description = form.get("description")
    attachment.maskhub_user_id = get_current_user().id
    attachment.updated_date = func.now()

    if form.get("meta"):
        attachment.meta = json.loads(convert_to_json_compatible(form.get("meta")))
        flag_modified(attachment, "meta")

    if files.get("file_"):
        file_ = files.get("file_")
        file_contents, extension = _get_file_details(file_)
        path = get_attachment_filename(attachment.target_model_name, attachment.target_model_id, extension)
        attachment.extension = extension
        delete_attachment_file(attachment)
        attachment.path = path
        store_attachment_file(path, io.BytesIO(file_contents))
        attachment.size = _get_file_size(attachment)

    models.db.session.add(attachment)
    models.db.session.commit()

    return attachment


def delete_attachment(attachment_id: int):
    attachment = models.Attachment.query.get_or_404(attachment_id)
    delete_attachment_file(attachment)
    models.db.session.delete(attachment)
    models.db.session.commit()
    if request.referrer and "api" not in request.referrer:
        flash(f"Deleted attachment #{attachment.id} from {attachment.target_model_name} #{attachment.target_model_id}.")
        url_params = {f"{attachment.target_model_name}_id": attachment.target_model_id}
        return redirect(url_for(f"frontend.{attachment.target_model_name}_attachments", **url_params))


def download_attachment(attachment_id: int):
    attachment = models.Attachment.query.get_or_404(attachment_id)
    download_name = f"{attachment.target_model_name}_{attachment.target_model_id}{attachment.extension}"
    return send_file(get_attachment_file(attachment.path), as_attachment=True, download_name=download_name, mimetype="octet-stream")


def _get_file_details(file_) -> Tuple[bytes, str, str]:
    file_contents = file_.read()
    extension = Path(file_.filename).suffix
    return file_contents, extension


def _get_file_size(attachment: models.Attachment) -> int:
    if aws.should_store_in_s3(current_app.config["STORAGE"]):
        return aws.get_size(key=attachment.path)
    else:
        filepath = Path(f"{current_app.config['STORAGE']}/{attachment.path}")
        return filepath.stat().st_size


def validate_target_model_instance(model_name: str, model_id: int):
    model = models.lookup(model_name)
    if not model:
        raise LookupError(f"Could not find model {model_name} in db models.")
    if not model.query.get(model_id):
        raise LookupError(f"Could not find ID {model_id} for model {model_name} in the database.")
