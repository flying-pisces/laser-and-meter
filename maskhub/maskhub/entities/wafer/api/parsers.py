from flask_restx import reqparse

from maskhub.core.api.v2.crud import get_put_parser

wafer = reqparse.RequestParser()
wafer.add_argument("name", required=True)
wafer.add_argument("description")
wafer.add_argument("meta")
wafer.add_argument("lot_id", type=int, required=True)
wafer.add_argument(
    "reference_wafer_ids",
    help="Reference wafer ID to associate to the wafer",
    location="form",
    type=int,
    action="append",
    required=False,
)

wafer_query = get_put_parser(wafer)
