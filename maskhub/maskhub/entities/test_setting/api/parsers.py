from flask_restx import reqparse
from flask_restx import inputs

test_setting = reqparse.RequestParser()
test_setting.add_argument("name", required=True)
test_setting.add_argument("description")
test_setting.add_argument("test_method_id", type=int)
test_setting.add_argument("test_setting")
test_setting.add_argument("is_ready_for_test", type=inputs.boolean)
