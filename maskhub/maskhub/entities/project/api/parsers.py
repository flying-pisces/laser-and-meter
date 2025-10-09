from flask_restx import reqparse, inputs

project = reqparse.RequestParser()
project.add_argument("name", help="e.g. IMEC09", required=True)
project.add_argument("owner_id", type=int, help="Owner of the Project", required=True)
project.add_argument("description", help="A helpful description")
project.add_argument(
    "is_protected",
    type=inputs.boolean,
    help="Whether the project contains sensitive design data",
)
