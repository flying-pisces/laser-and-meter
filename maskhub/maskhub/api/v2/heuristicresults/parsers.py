from flask_restx import inputs, reqparse
from maskhub.core.api.v2.utils import json_string

json_string.__schema__ = {"type": "string", "format": "json"}

heuristicresult = reqparse.RequestParser()
heuristicresult.add_argument("meta", type=json_string, help="Metadata", required=False)
heuristicresult.add_argument(
    "success", type=inputs.boolean, help="Success or failure", required=True
)
heuristicresult.add_argument(
    "ready",
    type=inputs.boolean,
    help="Whether heuristic has been calculated",
    required=True,
)  # TODO: get rid of this...
heuristicresult.add_argument("heuristic_id", type=int, help="Heuristic", required=True)
heuristicresult.add_argument(
    "measurement_id", type=int, help="Measurement", required=True
)
