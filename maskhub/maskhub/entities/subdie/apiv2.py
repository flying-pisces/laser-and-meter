from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.subdie.api import subdie_api
from maskhub.entities.subdie.api import parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.Subdie,
            "Subdies defined under a tapeout",
            parsers.subdie,
            schemas.Subdie,
        )
        api.add_namespace(subdie_api, "/subdies")
