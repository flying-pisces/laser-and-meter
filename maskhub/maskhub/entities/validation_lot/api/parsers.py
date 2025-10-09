from flask_restx import inputs, reqparse
from maskhub.entities.validation_lot.enums import WaferTypes


validation_lot = reqparse.RequestParser()
validation_lot.add_argument("name", help="Name of the validation lot", required=True)
validation_lot.add_argument("description", help="A helpful description")
validation_lot.add_argument("expected_number_of_wafers", required=True, type=int, help="Number of wafers expected for the validation lot.")
validation_lot.add_argument(
    "estimated_arrival_date",
    required=True,
    type=inputs.datetime_from_iso8601,
    help="Expected arrival date of the validation lot.",
)
validation_lot.add_argument(
    "wafer_type", help="Wafer type, typically full-flow or short-loop", choices=[wafer_type.value for wafer_type in WaferTypes]
)
validation_lot.add_argument("box_thickness_um", help="Bottom oxide layer thickness in um")
validation_lot.add_argument("tox_thickness_um", help="Top oxide layer thickness in um")
validation_lot.add_argument("mask_id", type=int, required=True, help="Mask ID tied to the validation lot.")
