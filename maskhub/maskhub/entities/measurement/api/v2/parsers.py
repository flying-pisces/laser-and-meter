import werkzeug.datastructures
from flask_restx import inputs, reqparse
from maskhub.entities.measurement.process import MEASUREMENT_ASSOCIATIONS


measurement = reqparse.RequestParser()
measurement.add_argument("owner_id", type=int)
measurement.add_argument("type", type=str, required=True)
measurement.add_argument("teststation_id", type=int)
measurement.add_argument("die_id", type=int, required=True)
measurement.add_argument("device_id", type=int, required=True)
measurement.add_argument("run_id", type=int, required=True)
measurement.add_argument(
    "sequence",
    type=inputs.positive,
    help="The sequence within the run (must be greater than zero)",
)
measurement.add_argument(
    "data",
    type=werkzeug.datastructures.FileStorage,
    help="Raw data as CSV, JSON or HD5",
    location="files",
    required=True,
)
measurement.add_argument("meta", help="JSON metadata")
measurement.add_argument("is_bad", type=inputs.boolean)
measurement.add_argument("is_por", type=inputs.boolean)
measurement.add_argument("process_step_id", type=int)
measurement.add_argument("test_station_id", type=int)
measurement.add_argument(
    "start_time",
    type=str,
    required=False,
    help="ISO 8601 timestamp (e.g. 2025-08-05T14:30:00Z) denoting the time the tester started the measurement.",
)
measurement.add_argument(
    "end_time",
    type=str,
    required=False,
    help="ISO 8601 timestamp (e.g. 2025-08-05T14:30:00Z) denoting the time the tester finished the measurement.",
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
