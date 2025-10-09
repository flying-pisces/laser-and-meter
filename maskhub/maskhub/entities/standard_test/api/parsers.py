import werkzeug.datastructures
from flask_restx import reqparse

standard_test = reqparse.RequestParser()
standard_test.add_argument("name", help="Name of the Standard Test", required=True)
standard_test.add_argument("description", help="A helpful description")
standard_test.add_argument("mask_id", type=int, required=True)

runfile = reqparse.RequestParser()
runfile.add_argument(
    "runfile",
    type=werkzeug.datastructures.FileStorage,
    help="Test Run File, CSV/XLSX",
    location="files",
    required=True,
)

generate_runfile = reqparse.RequestParser()
generate_runfile.add_argument(
    "waferdie",
    location="form",
    help="Whether to generate a wafer or die runfile. If not 'wafer', then assumes die."
)
generate_runfile.add_argument(
    "testtype",
    location="form",
    help="Test type for runfile generation - electrical or optical. If left empty, then assumes electroptical"
)
