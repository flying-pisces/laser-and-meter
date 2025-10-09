from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.wafer.api import wafer_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(wafer_api, "/wafers")
        crud.autocrud(
            api,
            models.Wafer,
            "Individual silicon wafers",
            parsers.wafer,
            schemas.Wafer,
            crud.Components.SINGLE,
        )
