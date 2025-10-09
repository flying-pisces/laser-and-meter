from maskhub import models
from maskhub.core.api.v2 import crud
from maskhub.entities.port.api import port_api, parsers, schemas
from maskhub.core.api.v2 import ModelAPIv2


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(port_api, "/ports")
        crud.autocrud(
            api,
            models.Port,
            "Port definition",
            parsers.port,
            schemas.Port,
        )
