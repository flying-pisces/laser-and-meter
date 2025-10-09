from flask_restx import reqparse


circuits = reqparse.RequestParser()
circuits.add_argument(
    "name", help="Name of the circuit", location="form", required=True
)
circuits.add_argument(
    "mask_id", type=int, help="ID of the mask", location="form", required=True
)
circuits.add_argument(
    "subdie_name", help="Name of the subdie", location="form", required=True
)
circuits.add_argument("meta", location="form", help="JSON metadata")
circuits.add_argument(
    "circuit_type",
    help="The type of the circuit",
    location="form",
    required=True,
)

circuit_put = reqparse.RequestParser()
circuit_put.add_argument(
    "name", help="Name of the circuit", location="form", required=False
)
circuit_put.add_argument(
    "subdie_id", type=int, help="ID of the subdie", location="form", required=False
)
circuit_put.add_argument(
    "meta", type=str, location="form", help="JSON metadata", required=False
)
circuit_put.add_argument(
    "circuit_type",
    help="The type of the circuit",
    location="form",
    required=False,
)
