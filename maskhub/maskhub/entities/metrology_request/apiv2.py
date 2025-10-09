from flask import abort, request
from flask_restx import Namespace, Resource

from maskhub import models
from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.metrology_request.post_metrology_request import create_metrology_request_with_steps
from maskhub.entities.metrology_request.utils import create_metrology_request
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.metrology_request.api import parsers, schemas


metrologyrequest_api = Namespace("metrology_requests", "Metrology Requests")


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(metrologyrequest_api, "/metrology_requests")


@metrologyrequest_api.route("/<int:id>", endpoint="metrology_request")
class MetrologyRequestResource(Resource):
    """Single metrology request"""

    def get(self, id):
        """Get a metrology request"""
        metrology_request = models.MetrologyRequest.query.get_or_404(id)
        return schemas.MetrologyRequest().dump(metrology_request)


@metrologyrequest_api.route("/", endpoint=metrologyrequest_api.name)
class MetrologyRequestsResource(Resource):
    """All metrology requests"""

    def get(self):
        """Get all metrology requests"""
        metrology_requests = models.MetrologyRequest.query.all()
        return schemas.MetrologyRequest(many=True).dump(metrology_requests)

    @metrologyrequest_api.expect(parsers.metrologyrequest_post)
    @metrologyrequest_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Post / patch a metrology request"""
        metrology_request_args = {
            "request_name": request.form.get("request_name"),
            "priority": request.form.get("priority"),
            "wafer_name": request.form.get("wafer_name"),
            "chip": request.form.get("chip"),
        }
        metrology_request = create_metrology_request(**metrology_request_args)
        return schemas.MetrologyRequest().dump(metrology_request)


@metrologyrequest_api.route("/form", endpoint="metrology_requests_form")
class MetrologyRequestsFormResource(Resource):
    """Metrology request forms"""

    @metrologyrequest_api.expect(parsers.metrologyrequest_form_post)
    @metrologyrequest_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Post a metrology request form"""
        try:
            create_metrology_request_with_steps()
            return {'status': 'ok'}
        except Exception as e:
            abort(400, str(e.args[0]))
