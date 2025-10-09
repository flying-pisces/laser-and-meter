from maskhub.core.api.v2 import ModelAPIv2, crud
from maskhub.entities.test_setting.api import parsers, schemas
from maskhub import models


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.TestSetting,
            "Test setting defined under a test method",
            parsers.test_setting,
            schemas.Testsetting,
        )
