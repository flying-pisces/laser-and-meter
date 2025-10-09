from flask_restx import reqparse

optical_path = reqparse.RequestParser()

optical_path.add_argument("name", help="Name for the path")
optical_path.add_argument(
    "description", help="A helpful description of the optical path"
)
optical_path.add_argument("meta")

optical_path_subassembly_definition_association = reqparse.RequestParser()
optical_path_subassembly_definition_association.add_argument(
    "subassembly_definition_ids",
    help="Subassembly Definition IDs to associate to the Optical Path",
    location="form",
    type=int,
    action="append",
    required=True,
)
