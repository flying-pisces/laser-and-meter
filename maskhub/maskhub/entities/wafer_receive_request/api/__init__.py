from flask_restx import abort, Resource, Namespace
from maskhub import models
from maskhub.entities.wafer_receive_request.api import parsers, schemas
from maskhub.entities.wafer_receive_request.crud import create_wafer_receive_request_from_form, edit_wafer_receive_request_from_form
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token


wafer_receive_request_api = Namespace("wafer_receive_requests", "Logs the receipt of lots and wafers into inventory.")


@wafer_receive_request_api.route("/", endpoint="wafer_receive_requests")
class WaferReceiveRequests(Resource):
    @wafer_receive_request_api.expect(parsers.wafer_receive_request)
    @wafer_receive_request_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def post(self):
        try:
            wafer_receive_request = create_wafer_receive_request_from_form()
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        return schemas.WaferReceiveRequest().dump(wafer_receive_request)


@wafer_receive_request_api.route("/<id>", endpoint="wafer_receive_request")
class WaferReceiveRequestResource(Resource):
    def get(self, id):
        wafer_receive_request = models.WaferReceiveRequest.query.get_or_404(id)
        return schemas.WaferReceiveRequest().dump(wafer_receive_request)

    @wafer_receive_request_api.expect(parsers.wafer_receive_request)
    @wafer_receive_request_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def put(self, id):
        try:
            wafer_receive_request = models.WaferReceiveRequest.query.get_or_404(id)
            wafer_receive_request = edit_wafer_receive_request_from_form(wrr=wafer_receive_request)
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        return schemas.WaferReceiveRequest().dump(wafer_receive_request)

    @wafer_receive_request_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def delete(self, id):
        wafer_receive_request = models.WaferReceiveRequest.query.get_or_404(id)
        models.db.session.delete(wafer_receive_request)
        return {"success": 200}
