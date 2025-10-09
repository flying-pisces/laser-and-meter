from flask_restx import reqparse

fau_part = reqparse.RequestParser()
fau_part.add_argument("serial_number", help="Serial number of the fiber array", required=True)
fau_part.add_argument("fau_id", type=int, help="ID of the parent FAU", required=True)
