from flask_restx import reqparse

from maskhub.core.api.v2.crud import get_put_parser

die = reqparse.RequestParser()
die.add_argument("name", required=True)
die.add_argument("description")
die.add_argument("meta")
die.add_argument("x", type=int)
die.add_argument("y", type=int)
die.add_argument("wafer_id", type=int, required=True)

die_query = get_put_parser(die)

die_analysis = reqparse.RequestParser()
die_analysis.add_argument(
    "device_group_names",
    type="append",
    location="form",
    required=True,
    help="Comma-separated list of device group names for which to run die analysis",
)
