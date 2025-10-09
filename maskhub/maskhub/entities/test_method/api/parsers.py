from flask_restx import reqparse, inputs

test_method = reqparse.RequestParser()
test_method.add_argument("name", required=True)
test_method.add_argument("description")
test_method.add_argument("is_active", type=inputs.boolean, required=True)
test_method.add_argument("test_duration")
