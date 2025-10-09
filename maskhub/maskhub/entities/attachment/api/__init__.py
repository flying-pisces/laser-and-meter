from flask_restx import abort, Resource, Namespace
from maskhub import models
from maskhub.entities.attachment.api import parsers, schemas
from maskhub.entities.attachment.crud import (
    create_attachments,
    delete_attachment,
    edit_attachment,
    download_attachment,
    validate_target_model_instance
)
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.measurement.cloud_jobs.gf_ilots_crawler import trigger_gf_ilots_uploader


attachments_api = Namespace("attachments", "Generic files attached to database model instances.")


@attachments_api.route("/", endpoint="attachments")
class AttachmentsResource(Resource):
    @attachments_api.expect(parsers.attachments_post)
    @attachments_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def post(self):
        try:
            attachments = create_attachments()
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        for a in attachments:
            trigger_gf_ilots_uploader(a)
        return schemas.Attachment(many=True).dump(attachments)

    @attachments_api.expect(parsers.attachments_get)
    def get(self):
        args = parsers.attachments_get.parse_args()
        target_model_name = args["target_model_name"]
        target_model_id = args["target_model_id"]

        try:
            validate_target_model_instance(target_model_name, target_model_id)
            attachments = (
                models.Attachment.query
                .filter(models.Attachment.target_model_name == target_model_name)
                .filter(models.Attachment.target_model_id == target_model_id)
                .all()
            )
            return schemas.Attachment().dump(attachments, many=True)
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")


@attachments_api.route("/<id>", endpoint="attachment")
class AttachmentResource(Resource):
    def get(self, id):
        attachment = models.Attachment.query.get_or_404(id)
        return schemas.Attachment().dump(attachment)

    @attachments_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def delete(self, id):
        attachment = models.Attachment.query.get_or_404(id)
        delete_attachment(attachment.id)
        return {"success": 200}

    @attachments_api.expect(parsers.attachment_put)
    @attachments_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def put(self, id):
        attachment = models.Attachment.query.get_or_404(id)
        try:
            attachment = edit_attachment(attachment.id)
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        return schemas.Attachment().dump(attachment)


@attachments_api.route("/<id>/file", endpoint="attachment_file")
class AttachmentFileResource(Resource):
    def get(self, id):
        attachment = models.Attachment.query.get_or_404(id)
        return download_attachment(attachment.id)
