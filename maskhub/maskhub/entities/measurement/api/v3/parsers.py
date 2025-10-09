import werkzeug.datastructures
from flask_restx import reqparse
from maskhub.entities.measurement.process import MEASUREMENT_ASSOCIATIONS


measurement = reqparse.RequestParser()
measurement.add_argument("mask_id", type=int, location="form", help="Mask ID to post measurement under")
measurement.add_argument(
    "run_name",
    type=str,
    location="form",
    required=True,
    help="Measurement will be posted under this run name",
)
measurement.add_argument(
    "lot_name",
    type=str,
    location="form",
    help="Measurement will be posted under this lot name",
)
measurement.add_argument(
    "wafer_name",
    type=str,
    location="form",
    help="Measurement will be posted under this wafer name",
)
measurement.add_argument("die_x", type=int, location="form", help="Die x-coordinate to post measurement")
measurement.add_argument("die_y", type=int, location="form", help="Die y-coordinate to post measurement")
measurement.add_argument(
    "device_name",
    type=str,
    location="form",
    help="Measurement will be posted under this device name",
)
measurement.add_argument("type", type=str, location="form", required=True, help="Measurement type name to post")
measurement.add_argument(
    "test_station_name",
    type=str,
    location="form",
    required=True,
    help="Measurement test station name to post",
)
measurement.add_argument("tag", type=str, location="form", help="A tag to be displayed in the UI to identify the measurement")
measurement.add_argument("meta", type=str, location="form", help="JSON measurement settings")
measurement.add_argument("test_meta", type=str, location="form", help="JSON test/tool settings")
measurement.add_argument(
    "start_time",
    type=str,
    required=False,
    help="ISO 8601 timestamp (e.g. 2025-08-05T14:30:00Z) denoting the time the tester started the measurement.",
    location="form",
)
measurement.add_argument(
    "end_time",
    type=str,
    required=False,
    help="ISO 8601 timestamp (e.g. 2025-08-05T14:30:00Z) denoting the time the tester finished the measurement.",
    location="form",
)
measurement.add_argument(
    "raw_data",
    type=werkzeug.datastructures.FileStorage,
    help="Raw data as .parquet or .json",
    location="files",
    required=True,
)
for model, name in MEASUREMENT_ASSOCIATIONS:
    measurement.add_argument(
        f"{name}_ids",
        help=f"Associations to {model.__name__.title()}",
        location="form",
        type=int,
        action="append",
        required=False,
    )

measurements_subassemblies = reqparse.RequestParser()
measurements_subassemblies.add_argument(
    "run_name",
    type=str,
    location="form",
    required=True,
    help="Measurement will be posted under this run name",
)
measurements_subassemblies.add_argument(
    "subassembly_name",
    type=str,
    location="form",
    required=True,
    help="Measurement will be posted under this subassembly name",
)
measurements_subassemblies.add_argument(
    "optical_path_name",
    type=str,
    location="form",
    required=False,
    help="Measurement will be posted under this optical path name",
)
measurements_subassemblies.add_argument("type", type=str, location="form", required=True, help="Measurement type name to post")
measurements_subassemblies.add_argument(
    "test_station_name",
    type=str,
    location="form",
    required=True,
    help="Measurement test station name to post",
)
measurements_subassemblies.add_argument(
    "tag", type=str, location="form", help="A tag to be displayed in the UI to identify the measurement"
)
measurements_subassemblies.add_argument("meta", type=str, location="form", help="JSON measurement settings")
measurements_subassemblies.add_argument("test_meta", type=str, location="form", help="JSON test/tool settings")
measurements_subassemblies.add_argument(
    "start_time",
    type=str,
    required=False,
    help="ISO 8601 timestamp (e.g. 2025-08-05T14:30:00Z) denoting the time the tester started the measurement.",
    location="form",
)
measurements_subassemblies.add_argument(
    "end_time",
    type=str,
    required=False,
    help="ISO 8601 timestamp (e.g. 2025-08-05T14:30:00Z) denoting the time the tester finished the measurement.",
    location="form",
)
measurements_subassemblies.add_argument(
    "raw_data",
    type=werkzeug.datastructures.FileStorage,
    help="Raw data as .parquet or .json",
    location="files",
    required=True,
)

measurement_data = reqparse.RequestParser()
measurement_data.add_argument("meta", type=str, location="form", help="JSON measurement settings")
measurement_data.add_argument("test_meta", type=str, location="form", help="JSON test/tool settings")
measurement_data.add_argument(
    "raw_data",
    type=werkzeug.datastructures.FileStorage,
    help="Raw data as .parquet or .json",
    location="files",
)
