from flask_restx import reqparse

layermap = reqparse.RequestParser()
layermap.add_argument("name", required=True)
layermap.add_argument("description")
layermap.add_argument("mapping", location="form", required=True)
layermap.add_argument("raw")
