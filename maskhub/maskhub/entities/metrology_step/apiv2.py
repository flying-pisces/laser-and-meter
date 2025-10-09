
from flask import request
from flask_restx import Namespace, Resource

from maskhub import models
from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.metrology_step.api import parsers, schemas
from maskhub.entities.metrology_request.utils import create_metrology_step
from maskhub.core.auth.startup import require_api_token


metrologystep_api = Namespace("metrologysteps", "Metrology Steps")


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(metrologystep_api, metrologystep_api.path)


def _create_metrology_step(request):
    metrology_request_id = request.form["metrology_request_id"]
    metrology_step_args = {
        "recipe": request.form.get("recipe", ""),
        "instruction": request.form.get("instruction", ""),
        "station_name": request.form["station_name"],
        "status_code": models.MetrologyTestStatusCode.waiting_for_previous_test.value,
    }
    return create_metrology_step(metrology_request_id, **metrology_step_args)


@metrologystep_api.route("/<id>", endpoint="metrologystep")
class MetrologyStepResource(Resource):
    """Single metrology step"""

    def get(self, id):
        """Get a metrology request"""
        metrology_step = models.MetrologyStep.query.get_or_404(id)
        return schemas.MetrologyStep().dump(metrology_step)


@metrologystep_api.route("/", endpoint=metrologystep_api.name)
class MetrologyStepsResource(Resource):
    """All metrology steps"""

    def get(self):
        """Get all metrology steps"""
        metrology_steps = models.MetrologyStep.query.all()
        return schemas.MetrologyStep(many=True).dump(metrology_steps)

    @metrologystep_api.expect(parsers.metrologystep_post)
    @metrologystep_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Post a metrology step"""
        metrology_step = _create_metrology_step(request)
        return schemas.MetrologyStep().dump(metrology_step)
