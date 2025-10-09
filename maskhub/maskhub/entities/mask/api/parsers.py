import werkzeug.datastructures
from flask_restx import inputs, reqparse

from maskhub.core.api.v2.crud import get_put_parser
from maskhub.core.api.v2.utils import json_string

json_string.__schema__ = {"type": "string", "format": "json"}

mask = reqparse.RequestParser()
mask.add_argument("name", help="e.g. IMEC09", required=True)
mask.add_argument("description", help="A helpful description")
mask.add_argument("mes_id", help="e.g. TESTSITE (used for MES import)")
mask.add_argument("project_id", type=int, help="ID of the project")
mask.add_argument("layermap_id", type=int, help="ID of the layermap")
mask.add_argument("testsite_id", type=int, help="ID of the testsite")
mask.add_argument("tags", type=str, help="Comma-separated list of tags")
mask.add_argument(
    "is_under_active_testing",
    type=inputs.boolean,
    help="Should the mask be included in the Test Request form?",
)

mask_query = get_put_parser(mask)

mask_gds = reqparse.RequestParser()
mask_gds.add_argument(
    "gds",
    type=werkzeug.datastructures.FileStorage,
    help="GDS file",
    location="files",
    required=True,
)

mask_json = reqparse.RequestParser()
mask_json.add_argument(
    "json",
    type=werkzeug.datastructures.FileStorage,
    help="JSON file containing metadata, refer to docs for schema",
    location="files",
    required=True,
)

mask_manifest = reqparse.RequestParser()
mask_manifest.add_argument(
    "manifest",
    type=werkzeug.datastructures.FileStorage,
    help="Manifest file, CSV",
    location="files",
    required=True,
)

analysis_config = reqparse.RequestParser()
analysis_config.add_argument(
    "analysis_config",
    type=werkzeug.datastructures.FileStorage,
    help="Analysis Config file, CSV",
    location="files",
    required=True,
)

mask_circuit_screening_config = reqparse.RequestParser()
mask_circuit_screening_config.add_argument(
    "json",
    type=werkzeug.datastructures.FileStorage,
    help="JSON file containing circuit screening configuration for the mask",
    location="files",
    required=True,
)

mask_devices = reqparse.RequestParser()
mask_devices.add_argument("visible", type=inputs.boolean, default=False)
mask_devices.add_argument("limit", type=int)
mask_devices.add_argument("device_group_name", type=str)
