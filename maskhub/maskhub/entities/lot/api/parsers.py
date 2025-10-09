from flask_restx import reqparse

from maskhub.core.api.v2.crud import get_put_parser

lot = reqparse.RequestParser()
lot.add_argument("name", help="Name of the lot", required=True)
lot.add_argument("description", help="A helpful description")
lot.add_argument("meta", help="JSON metadata")
lot.add_argument("project_id", type=int, required=True)

lot_query = get_put_parser(lot)
