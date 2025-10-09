from flask_restx import reqparse

from maskhub.core.api.v2.utils import json_string


metrologyrequest_post = reqparse.RequestParser()
metrologyrequest_post.add_argument(
    "request_name",
    type=str,
    default="",
    location="form",
    help="Name of request",
)
metrologyrequest_post.add_argument(
    "priority",
    type=int,
    default=1,
    choices=[0, 1, 2],
    location="form",
    help="Priority from low (2) to high (0)",
)
metrologyrequest_post.add_argument(
    "wafer_name",
    type=str,
    location="form",
    required=True,
    help="Wafer ID. Must be 12 alphanumeric characters",
)
metrologyrequest_post.add_argument(
    "chip",
    type=int,
    default=None,
    location="form",
    help="Chip number. Leave empty if this is a wafer-level test",
)


metrologyrequest_form_post = reqparse.RequestParser()
metrologyrequest_form_post.add_argument(
    "JSON",
    type=json_string,
    location="form",
    required=True,
    help=(
        "JSON containing MetrologyRequest, MetrologyStep, and MetrologyData data formatted correctly"
    )
)
