from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.device_group.api import parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.DeviceGroup,
            "Devices grouped into design-of-experiments",
            parsers.devicegroup,
            schemas.DeviceGroup,
        )
