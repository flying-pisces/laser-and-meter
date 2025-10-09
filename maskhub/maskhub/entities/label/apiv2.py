from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.label.api import parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api, models.Label, "GDS labels and optical I/O", parsers.label, schemas.Label
        )
