from flask_restx import inputs, reqparse
from maskhub.entities.wafer_receive_request.enums import Foundries

wafer_receive_request = reqparse.RequestParser()
wafer_receive_request.add_argument("description", location="form", help="A helpful description")
wafer_receive_request.add_argument(
    "validation_lot_id",
    location="form",
    type=int,
    required=True,
    help="The MaskHub primary key associated with the validation lot model corresponding to this wafer receive request.",
)
wafer_receive_request.add_argument(
    "estimated_arrival_date",
    required=True,
    type=inputs.datetime_from_iso8601,
    location="form",
    help="Expected arrival date of the material.",
)
wafer_receive_request.add_argument(
    "tracking_id", location="form", required=True, help="Tracking identifier for the shipment associated with this wafer receive request."
)
wafer_receive_request.add_argument(
    "vendor_lot_name", location="form", required=True, help="Vendor Lot ID corresponding to this wafer receive request."
)
wafer_receive_request.add_argument(
    "foundry",
    help="Name of the foundry where the lot will be fabricated.",
    location="form",
    required=True,
    choices=[foundry.value for foundry in Foundries],
)
wafer_receive_request.add_argument(
    "wafer_names",
    help="Enter one or more Wafer IDs. Use commas to separate multiple values (e.g., 'W123, W124, W125').",
    location="form",
    required=True,
)
