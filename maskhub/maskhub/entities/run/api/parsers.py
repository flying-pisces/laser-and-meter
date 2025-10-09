import werkzeug.datastructures
from flask_restx import inputs, reqparse
from maskhub.core.api.v2.utils import json_string, json_string_no_nan

json_string_no_nan.__schema__ = {"type": "string", "format": "json"}
json_string.__schema__ = {"type": "string", "format": "json"}

run = reqparse.RequestParser()
run.add_argument("name", help="Name of the Run", required=True)
run.add_argument("description", help="A helpful description")
run.add_argument("project_id", type=int, required=False)
run.add_argument("mask_id", type=int, required=False)
run.add_argument("config", type=json_string_no_nan)
run.add_argument("calibration", type=json_string_no_nan)
run.add_argument(
    "planned_measurements",
    type=json_string,
    help="The measurements planned for the run",
)
run.add_argument("test_request_id", type=int, required=False)
run.add_argument("subassembly_test_request_id", type=int, required=False)
run.add_argument("is_bad", type=inputs.boolean)
run.add_argument("is_por", type=inputs.boolean)
run.add_argument("is_spc", type=inputs.boolean)
run.add_argument("expected_measurement_count", type=int)
run.add_argument("expected_material_counts", type=str)
run.add_argument("test_software_name")
run.add_argument("test_software_version")
run.add_argument("test_software_guid")
run.add_argument(
    "runfile",
    type=werkzeug.datastructures.FileStorage,
    help="Run file, XLSX",
    location="files",
    required=False,
)


run_runfile = reqparse.RequestParser()
run_runfile.add_argument(
    "runfile",
    type=werkzeug.datastructures.FileStorage,
    help="Run file, XLSX",
    location="files",
    required=False,
)

run_analysis = reqparse.RequestParser()

run_heuristics = reqparse.RequestParser()

run_flags = reqparse.RequestParser()
run_flags.add_argument(
    "flag",
    type=str,
    choices=["POR", "BAD", "UNMARK"],
    location="form",
    help="Choose from POR, BAD, UNMARK flags",
)
