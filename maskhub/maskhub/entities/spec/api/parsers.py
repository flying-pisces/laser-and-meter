from flask_restx import reqparse
from werkzeug.datastructures import FileStorage

spec = reqparse.RequestParser()
spec.add_argument("name", help="A helpful name for the spec", required=True)
spec.add_argument("description", help="A helpful description")

spec_bulk = reqparse.RequestParser()
spec_bulk.add_argument(
    "spec_bulk_new",
    type=FileStorage,
    help="Spec list, CSV",
    location="files",
    required=True,
)
