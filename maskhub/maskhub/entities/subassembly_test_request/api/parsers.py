from flask_restx import (
    inputs,
    reqparse,
)

subassembly_test_requests = reqparse.RequestParser()
subassembly_test_requests.add_argument(
    "need_by_date",
    type=inputs.datetime_from_iso8601,
    location="form",
    help="Date the subassembly definition needs to be completed.",
)
subassembly_test_requests.add_argument(
    "priority",
    type=str,
    location="form",
    required=True,
    help="Relative priority of the request.",
)
subassembly_test_requests.add_argument(
    "test_objective",
    type=str,
    location="form",
    required=True,
    help="Objective of the subassembly test request",
)
subassembly_test_requests.add_argument(
    "test_instructions",
    type=str,
    location="form",
    required=True,
    help="Test guidelines on how to conduct the test",
)
subassembly_test_requests.add_argument(
    "subassembly_ids",
    type=int,
    location="form",
    required=False,
    help="Subassembly IDs to associate to the subassembly test request",
    action="append",
)
