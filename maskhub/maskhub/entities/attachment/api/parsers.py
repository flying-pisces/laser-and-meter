import werkzeug.datastructures
from flask_restx import reqparse


attachments_post = reqparse.RequestParser()
attachments_post.add_argument(
    "target_model_name",
    type=str,
    location="form",
    required=True,
    help="Target model name to post attachment under",
)
attachments_post.add_argument(
    "target_model_id",
    type=int,
    location="form",
    required=True,
    help="Target model ID to post attachment under",
)
attachments_post.add_argument(
    "name", type=str, location="form", required=True, help="Name to give attachment"
)
attachments_post.add_argument(
    "description",
    type=str,
    location="form",
    required=False,
    help="Human-readable description for attachment",
)
attachments_post.add_argument(
    "meta", type=str, location="form", required=False, help="Attachment details - JSON serializable"
)
attachments_post.add_argument(
    "files",
    type=werkzeug.datastructures.FileStorage,
    action='append',
    help="File to attach",
    location="files",
    required=True,
)

attachments_get = reqparse.RequestParser()
attachments_get.add_argument(
    "target_model_name",
    type=str,
    required=True,
    help="Target model name to get attachments for",
)
attachments_get.add_argument(
    "target_model_id",
    type=int,
    required=True,
    help="Target model ID to get attachments form",
)

attachment_put = reqparse.RequestParser()
attachment_put.add_argument(
    "name", type=str, location="form", required=False, help="Update attachment name"
)
attachment_put.add_argument(
    "description",
    type=str,
    location="form",
    required=False,
    help="Update attachment",
)
attachment_put.add_argument(
    "meta",
    type=str,
    location="form",
    required=False,
    help="Update attachment details - JSON serializable",
)
attachment_put.add_argument(
    "file_",
    type=werkzeug.datastructures.FileStorage,
    help="Update file on attachment",
    location="files",
    required=False,
)
