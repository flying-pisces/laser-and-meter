from flask_restx import reqparse
from maskhub.core.api.v2.utils import json_string

json_string.__schema__ = {"type": "string", "format": "json"}

cell = reqparse.RequestParser()
cell.add_argument("name", required=True)
cell.add_argument("description")
cell.add_argument("mask_id", type=int, required=True)
cell.add_argument("meta", type=json_string, required=True)

cell_meta = reqparse.RequestParser()
cell_meta.add_argument("meta", location="json", required=True)

cell_geometry = reqparse.RequestParser()
cell_geometry.add_argument("recursion_depth", type=int)
