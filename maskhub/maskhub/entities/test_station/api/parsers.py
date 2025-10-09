from flask_restx import reqparse

teststation = reqparse.RequestParser()
teststation.add_argument("name", help="AKA tester_id", required=True)
teststation.add_argument("description", help="A helpful description")
teststation.add_argument("meta")
teststation.add_argument("status")
teststation.add_argument("code", type=int)
teststation.add_argument("version")

teststation_signal = reqparse.RequestParser()
teststation_signal.add_argument("hostname", type=str, required=True)
teststation_signal.add_argument("version", type=str, required=False)
teststation_signal.add_argument("meta", type=str, required=False)
