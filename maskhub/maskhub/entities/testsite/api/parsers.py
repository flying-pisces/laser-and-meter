import werkzeug.datastructures
from flask_restx import reqparse
from maskhub.core.api.v2.utils import json_string

json_string.__schema__ = {"type": "string", "format": "json"}

testsite = reqparse.RequestParser()
testsite.add_argument("name", required=True)
testsite.add_argument("description")
testsite.add_argument("meta", type=json_string)
testsite.add_argument("project_id", type=int, required=True)
testsite.add_argument("wafer_dies", type=json_string)
testsite.add_argument("die_size_x", type=int)
testsite.add_argument("die_size_y", type=int)
testsite.add_argument("die_offset_x", type=int)
testsite.add_argument("die_offset_y", type=int)
testsite.add_argument("die_selection_presets", type=json_string)

testsite_wafer_map = reqparse.RequestParser()
testsite_wafer_map.add_argument(
    "wafer_map",
    type=werkzeug.datastructures.FileStorage,
    help="Image describing the wafer and/or die map",
    location="files",
    required=True,
)
