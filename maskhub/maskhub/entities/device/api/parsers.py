from flask_restx import reqparse

device = reqparse.RequestParser()
device.add_argument("cell_id", type=int, required=True)
device.add_argument("x", type=float, required=True)
device.add_argument("y", type=float, required=True)
