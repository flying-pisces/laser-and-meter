from flask_restx import reqparse

testrequestgroup = reqparse.RequestParser()
testrequestgroup.add_argument("name", required=True, location="form")
testrequestgroup.add_argument("description", location="form")
testrequestgroup.add_argument("meta", location="form")
testrequestgroup.add_argument("user_id", type=int, location="form")
