from maskhub import models
from maskhub.core.api.v2 import ModelAPIv2, crud
from maskhub.entities.box.api import parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.Box,
            "Boxes",
            parsers.box,
            schemas.Box,
            overwrite_namespace_name="box",
        )
