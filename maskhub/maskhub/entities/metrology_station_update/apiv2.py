from flask_restx import Namespace
from maskhub import models
from maskhub.core.api.v2 import ModelAPIv2, crud
from maskhub.entities.metrology_station_update.api import parsers, schemas


metrologystationupdates_api = Namespace(
    "metrologystationupdates", "Metrology Station Updates"
)


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(metrologystationupdates_api, "/metrologystationupdates")
        crud.autocrud(
            api,
            models.MetrologyStationUpdate,
            "Metrology Station Update",
            parsers.metrologystationupdate,
            schemas.MetrologyStationUpdate,
            crud.Components.BOTH,
        )
