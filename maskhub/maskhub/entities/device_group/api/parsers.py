from flask_restx import reqparse

devicegroup = reqparse.RequestParser()
devicegroup.add_argument("name", required=True)
devicegroup.add_argument("description")
devicegroup.add_argument("type")
devicegroup.add_argument("owner")
devicegroup.add_argument("mask_id")
devicegroup.add_argument("devices", type="append")
