from flask_restx import reqparse

dataset_create_from_run = reqparse.RequestParser()
dataset_create_from_run.add_argument(
    "run_id",
    type=int,
    required=True,
    help="The run which should be converted into a dataset",
)

dataset_add_measurements = reqparse.RequestParser()
dataset_add_measurements.add_argument(
    "measurement_ids",
    type=int,
    required=True,
    location="form",
    action="append",
    help="Measurement ids to add to the dataset.",
)
