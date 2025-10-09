from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.lot.api import lot_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(lot_api, "/lots")
        crud.autocrud(
            api,
            models.Lot,
            "Collections of wafers",
            parsers.lot,
            schemas.Lot,
            crud.Components.SINGLE,
        )
