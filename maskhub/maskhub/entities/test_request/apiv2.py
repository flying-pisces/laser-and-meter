from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.test_request.api import test_request_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(test_request_api, "/testrequests")
