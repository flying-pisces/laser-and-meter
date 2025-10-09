import werkzeug.datastructures
from flask_restx import reqparse

from maskhub.core.api.v2.utils import json_string_no_nan

subdie = reqparse.RequestParser()
subdie.add_argument("name", help="Name of the subdie", required=True)
subdie.add_argument("description", help="A helpful description")
subdie.add_argument("mask_id", type=int, help="The MaskHub ID of the parent mask", required=True)
subdie.add_argument("mes_id", help="The MES character ID of the subdie")
subdie.add_argument("lower_left_x", type=float, help=("X coordinate of the lower left corner of the bounding box in the GDS",))
subdie.add_argument("lower_left_y", type=float, help=("Y coordinate of the lower left corner of the bounding box in the GDS",))
subdie.add_argument("length_x_um", type=float, help="Length of the subdie along the x-axis in microns")
subdie.add_argument("length_y_um", type=float, help="Length of the subdie along the y-axis in microns")
subdie.add_argument("arena_part_number", help="Part number in Arena")
subdie.add_argument("analysis_configs", type=json_string_no_nan, help="analysis_configs required for circuit screening")
subdie.add_argument("fom_netlist", type=json_string_no_nan, help="fom_netlist required for circuit screening")
subdie.add_argument("bins", type=json_string_no_nan, help="bins required for circuit screening")


subdie_circuit_screening_config = reqparse.RequestParser()
subdie_circuit_screening_config.add_argument(
    "json",
    type=werkzeug.datastructures.FileStorage,
    help="JSON file containing circuit screening configuration for the mask",
    location="files",
    required=True,
)

standard_test_subdie_association = reqparse.RequestParser()
standard_test_subdie_association.add_argument(
    "standard_test_ids",
    help="The standard tests the subdie must be tested with for circuit screening",
    location="form",
    type=int,
    action="append",
    required=True,
)
