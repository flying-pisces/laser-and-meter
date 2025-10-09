from flask_restx import Namespace, Resource

from maskhub import models
from maskhub.core.api.v2.crud import default_model_search
from maskhub.entities.lot.api import parsers, schemas
from maskhub.core.auth.startup import require_api_token
from maskhub.core.upsert import upsert


lot_api = Namespace("lots", "Lot data")


@lot_api.route("/", endpoint="lots")
class LotsResource(Resource):
    """All lots"""

    @lot_api.expect(parsers.lot_query)
    def get(self):
        return default_model_search(models.Lot, parsers.lot_query, schemas.Lot)

    @lot_api.expect(parsers.lot)
    @lot_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Create a new Lot or return existing based on name"""
        args = parsers.lot.parse_args()
        lot = upsert(models.Lot, args, "name", "project_id")
        return schemas.Lot().dump(lot)
