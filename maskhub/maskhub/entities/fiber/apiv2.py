from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.fiber.api import fiber_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(fiber_api, "/fibers")
        crud.autocrud(
            api,
            models.Fiber,
            "Fiber definition",
            parsers.fiber,
            schemas.Fiber,
        )
