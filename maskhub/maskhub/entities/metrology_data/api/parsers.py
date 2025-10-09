from flask_restx import reqparse


metrologydata_post = reqparse.RequestParser()
metrologydata_post.add_argument(
    "filename",
    type=str,
    location="form",
    required=True,
    help="Filename with path to link",
)
metrologydata_post.add_argument(
    "metrology_step_id",
    type=int,
    location="form",
    required=True,
    help="MetrologyStep ID that generated this file",
)
