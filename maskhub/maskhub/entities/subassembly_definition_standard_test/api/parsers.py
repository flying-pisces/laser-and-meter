from flask_restx import reqparse
from werkzeug.datastructures import FileStorage

sad_standard_test = reqparse.RequestParser()
sad_standard_test.add_argument("name", help="Name of the Standard Test", required=True)
sad_standard_test.add_argument("description", help="A helpful description")
sad_standard_test.add_argument(
    "subassembly_definitions",
    help="Subassembly Definition IDs to associate the subassembly definitions to the standard test",
    location="form",
    type=int,
    action="append",
    required=False,
)
sad_standard_test.add_argument(
    "compatible_stations",
    help="Test Station ID to associate compatible statiosn to the subassembly definition standard test",
    location="form",
    type=int,
    action="append",
    required=False,
)

runfile = reqparse.RequestParser()
runfile.add_argument(
    "runfile",
    type=FileStorage,
    help="Test Run File, CSV/XLSX",
    location="files",
    required=True,
)
