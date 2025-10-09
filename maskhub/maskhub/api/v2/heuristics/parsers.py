from flask_restx import reqparse
from maskhub.core.api.v2.utils import json_string

json_string.__schema__ = {"type": "string", "format": "json"}

heuristic = reqparse.RequestParser()
heuristic.add_argument("name", help="Name", required=True)
heuristic.add_argument("description", help="A helpful description")
heuristic.add_argument(
    "message", help="Message which is shown on failure", required=True
)
heuristic.add_argument("function", help="Function which is evaluated", required=True)
heuristic.add_argument(
    "criteria",
    type=json_string,
    help="Criteria to find matching measurements",
    required=True,
)
heuristic.add_argument(
    "parameters",
    type=json_string,
    help="Parameters which are used by the heuristic",
    required=True,
)
