from botocore.exceptions import ClientError
from flask import send_file
from flask_restx import Namespace, Resource
from maskhub import models, storage
from maskhub.entities.testsite.api import parsers
from maskhub.core.auth.startup import require_api_token


testsite_api = Namespace("testsites", "Wafer and Test definitions for Masks")


@testsite_api.route("/<id>/wafer_map", endpoint="wafer_map_image")
class TestsiteWaferMapResource(Resource):
    def get(self, id):
        testsite = models.Testsite.query.get_or_404(id)

        try:
            wafer_map = storage.get_wafer_map(testsite)

            return send_file(
                wafer_map,
                mimetype="application/octet-stream",
                as_attachment=True,
                download_name=f"{testsite.name}.png",
            )
        except (FileNotFoundError, ClientError):
            return f"No wafer map image for {testsite.name}", 404

    @testsite_api.expect(parsers.testsite_wafer_map)
    @testsite_api.doc(security="apikey")
    @require_api_token()
    def post(self, id):
        args = parsers.testsite_wafer_map.parse_args()
        testsite = models.Testsite.query.get_or_404(id)
        storage.store_wafer_map(testsite, args["wafer_map"])
        return {"Uploaded Wafer Map": "OK"}
