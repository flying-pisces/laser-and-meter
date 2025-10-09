from datetime import datetime
from flask import request
from flask_restx import Namespace, Resource

from maskhub import models
from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.metrology_data.api import parsers, schemas
from maskhub.entities.metrology_request.metrology_data import trigger_measurement_data_parsing
from maskhub.core.auth.startup import require_api_token


metrologydata_api = Namespace("metrologydata", "Metrology Data")


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(metrologydata_api, metrologydata_api.path)


@metrologydata_api.route("/<id>", endpoint="metrologydatum")
class MetrologyDatumResource(Resource):
    """Single metrology data"""

    def get(self, id):
        """Get metrology data"""
        metrology_data = models.MetrologyData.query.get_or_404(id)
        return schemas.MetrologyData().dump(metrology_data)


@metrologydata_api.route("/", endpoint=metrologydata_api.name)
class MetrologyDataResource(Resource):
    """All metrology data"""

    def get(self):
        """Get all metrology data"""
        metrology_data = models.MetrologyData.query.all()
        return schemas.MetrologyData(many=True).dump(metrology_data)

    @metrologydata_api.expect(parsers.metrologydata_post)
    @metrologydata_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Post metrology data"""
        metrology_step_id = request.form.get("metrology_step_id")
        metrology_step = models.MetrologyStep.query.get_or_404(metrology_step_id)

        metrology_data = _get_or_create_metrology_data(request.form.get("filename"), metrology_step)
        models.db.session.add(metrology_data)
        models.db.session.commit()

        trigger_measurement_data_parsing(metrology_data)

        return schemas.MetrologyData().dump(metrology_data)


def _get_or_create_metrology_data(filename, metrology_step):
    existing_metrology_data = (
        models.MetrologyData.query
        .filter(models.MetrologyData.filename == filename)
        .one_or_none()
    )

    if existing_metrology_data is not None:
        existing_metrology_data.timestamp = datetime.utcnow()
        return existing_metrology_data
    else:
        return models.MetrologyData(
            filename=filename,
            metrology_step_id=metrology_step.id,
        )
