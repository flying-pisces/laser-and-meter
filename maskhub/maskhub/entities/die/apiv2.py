from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.die.api import die_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(die_api, "/dies")
        crud.autocrud(
            api,
            models.Die,
            "Pieces of a die",
            parsers.die,
            schemas.Die,
            crud.Components.SINGLE,
        )
