from flask_restx import inputs, reqparse


box = reqparse.RequestParser()
box.add_argument(
    "name",
    help="Qualitative name of the build",
    required=True,
)
box.add_argument(
    "arena_part_number",
    help="Part number associated with the build",
    required=True,
)
box.add_argument(
    "maskhub_user_id",
    help="The ID of the user who created the box instance",
    required=True,
)
box.add_argument(
    "updated_maskhub_user_id",
    help="The ID of the user who last updated the box instance",
)
box.add_argument(
    "assembled",
    help="Flag to track assembled vs. disassembled boxes",
    type=inputs.boolean,
)
box.add_argument(
    "experimental",
    help="Flag to track experimental vs. production boxes",
    type=inputs.boolean,
)
box.add_argument(
    "purpose",
    help="Purpose of the box assembly",
)
box.add_argument(
    "subassemblies",
    type=int,
    action="append",
    help="Integer foriegn key to build model"
)
box.add_argument(
    "meta",
    type=str,
    location="form",
    help="JSON metadata"
)
