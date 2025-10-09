from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.subassembly_test_request.api import subassembly_test_request_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(subassembly_test_request_api, "/subassemblytestrequests")
