from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.wafer_receive_request.api import wafer_receive_request_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(wafer_receive_request_api, "/wafer_receive_requests")
