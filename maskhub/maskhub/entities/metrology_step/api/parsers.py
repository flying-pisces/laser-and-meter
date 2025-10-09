from flask_restx import reqparse

metrologystep_post = reqparse.RequestParser()
metrologystep_post.add_argument(
    "recipe",
    type=str,
    default="",
    location="form",
    help="Recipe to use in this step",
)
metrologystep_post.add_argument(
    "instructions",
    type=str,
    default="",
    location="form",
    help="Instructions to use in this step",
)
metrologystep_post.add_argument(
    "station_name",
    type=str,
    required=True,
    location="form",
    help="Station to run this step on",
)
metrologystep_post.add_argument(
    "metrology_request_id",
    type=int,
    required=True,
    location="form",
    help="MetrologyRequest",
)
