from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.test_station.api import teststation_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(teststation_api, "/teststations")
        crud.autocrud(
            api,
            models.TestStation,
            "Test stations",
            parsers.teststation,
            schemas.TestStation,
        )
