from flask_restx import reqparse

teststationgroup = reqparse.RequestParser()
teststationgroup.add_argument("name", help="A helpful name for the group", required=True)
teststationgroup.add_argument("description", help="A helpful description")
teststationgroup.add_argument(
    "test_stations",
    help="Test Station IDs to associate to the group",
    location="form",
    type=int,
    action="append",
    required=True,
)
