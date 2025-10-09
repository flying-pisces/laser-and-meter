from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.fau_part.api import parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.FauPart,
            "Fiber Array Unit Part definition",
            parsers.fau_part,
            schemas.FauPart,
        )
