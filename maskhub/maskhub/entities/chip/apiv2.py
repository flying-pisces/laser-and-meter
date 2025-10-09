from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.chip.api import chips_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(chips_api, "/chips")
