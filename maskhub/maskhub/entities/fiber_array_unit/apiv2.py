from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.fiber_array_unit.api import parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.FiberArrayUnit,
            "Fiber Array Units definition",
            parsers.fiberarrayunit,
            schemas.FiberArrayUnit,
        )
