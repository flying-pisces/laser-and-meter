import werkzeug
from flask_restx import reqparse

study = reqparse.RequestParser()
study.add_argument("mask_id", type=int, required=True)
study.add_argument(
    "study_file",
    type=werkzeug.datastructures.FileStorage,
    help="Study file, JSON",
    location="files",
    required=True,
)
