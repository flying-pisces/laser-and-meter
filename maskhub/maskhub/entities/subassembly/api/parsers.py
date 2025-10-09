from flask_restx import inputs, reqparse

subassembly = reqparse.RequestParser()
subassembly.add_argument(
    "container_id",
    help="MES container ID associated with the subassembly",
    required=False,
)
subassembly.add_argument(
    "container_name",
    help="Subassembly container name",
    required=True,
)
subassembly.add_argument(
    "product_name",
    help="Subassembly product name",
    required=False,
)
subassembly.add_argument(
    "mes_last_changed_date",
    type=inputs.datetime_from_iso8601,
    help="Last time the container ID for the subassembly was changed in MES",
    required=True,
)
subassembly.add_argument(
    "last_changed_date",
    type=inputs.datetime_from_iso8601,
    help="Time the subassembly was last updated on TMDB",
    required=True,
)
subassembly.add_argument(
    "subassembly_request_id",
    type=int,
    help="Parent subassembly request ID",
    required=True,
)
subassembly.add_argument(
    "passed_specs_status",
    type=inputs.boolean,
    help="Flag that determines whether the subassembly passed its specs",
    required=False,
)
subassembly.add_argument(
    "meta",
    type=str,
    help="Metadata submitted to the subassembly",
    required=False,
)
