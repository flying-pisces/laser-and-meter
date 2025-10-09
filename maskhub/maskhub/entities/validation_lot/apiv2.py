from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.validation_lot.api import parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.ValidationLot,
            "Validation lots",
            parsers.validation_lot,
            schemas.ValidationLot,
            crud.Components.BOTH,
            overwrite_namespace_name="validation_lot",
        )
