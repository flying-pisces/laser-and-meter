from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.standard_test.api import standard_test_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(standard_test_api, "/standardtests")
