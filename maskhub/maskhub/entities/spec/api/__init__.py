from flask_restx import Namespace, Resource
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.spec.api import parsers
from maskhub.entities.spec.frontend import spec_bulk_new


specs_bulk_api = Namespace("analysis_specs", "Specs")


@specs_bulk_api.route("/bulk_new", endpoint="specs_bulk_new")
class SpecBulkResource(Resource):
    """Specs Bulk"""

    @specs_bulk_api.expect(parsers.spec_bulk)
    @specs_bulk_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Creates specs based on a file input"""
        spec_bulk_new()
        return {"statusCode": 200}
