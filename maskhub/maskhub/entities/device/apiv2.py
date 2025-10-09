from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.device.api import device_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(device_api, "/devices")
        crud.autocrud(
            api,
            models.Device,
            "Devices of a GDS cell at a specific location",
            parsers.device,
            schemas.Device,
            crud.Components.SINGLE,
        )
