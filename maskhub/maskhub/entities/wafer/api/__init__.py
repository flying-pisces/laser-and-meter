import json
from flask import abort
from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.core.api.v2.crud import default_model_search
from maskhub.core.auth.startup import require_api_token
from maskhub.core.upsert import upsert
from maskhub.core.associations import associate_references_to_dependent_model
from maskhub.entities.wafer.api import parsers, schemas


wafer_api = Namespace("wafers", "Wafer data")


@wafer_api.route("/", endpoint="wafers")
class WafersResource(Resource):
    """All wafers"""

    @wafer_api.expect(parsers.wafer_query)
    def get(self):
        return default_model_search(models.Wafer, parsers.wafer_query, schemas.Wafer)

    @wafer_api.expect(parsers.wafer)
    @wafer_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Create a new Wafer or return existing based on name and lot id"""
        args = parsers.wafer.parse_args()
        meta = args.get("meta") or "{}"
        try:
            meta_dict = json.loads(meta)
        except json.JSONDecodeError as e:
            abort(400, f"Could not parse wafer metadata as JSON: {str(e)}.")

        args["meta"] = meta_dict
        reference_wafer_ids = args.get("reference_wafer_ids")
        del args["reference_wafer_ids"]
        wafer = upsert(models.Wafer, args, "name", "lot_id", "meta")
        association_rows = [{"reference_model": models.Wafer, "reference_ids": reference_wafer_ids or []}]
        associate_references_to_dependent_model(wafer, association_rows)
        return schemas.Wafer().dump(wafer)
