from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.mask.api import mask_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(mask_api, "/masks")
