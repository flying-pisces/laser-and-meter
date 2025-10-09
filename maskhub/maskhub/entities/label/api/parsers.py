from flask_restx import inputs, reqparse

label = reqparse.RequestParser()
label.add_argument("text", required=True)
label.add_argument("is_input", type=inputs.boolean)
label.add_argument("type")
label.add_argument("meta")
label.add_argument("x", type=float, required=True)
label.add_argument("y", type=float, required=True)
label.add_argument("cell_id", type=int, required=True)
