from maskhub.core.api.v2 import ModelAPIv2
from flask_restx import Namespace
from maskhub import models
from maskhub.core.api.v2 import crud
from maskhub.entities.metrology_station.api import parsers, schemas


metrologystation_api = Namespace("metrologystations", "Metrology Stations")


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(metrologystation_api, "/metrologystations")
        crud.autocrud(
            api,
            models.MetrologyStation,
            "Metrology Station",
            parsers.metrologystation,
            schemas.MetrologyStation,
            crud.Components.MULTI,
        )
