from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.test_station_group.api import parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.TestStationGroup,
            "Test station Groups",
            parsers.teststationgroup,
            schemas.TestStationGroup,
        )
