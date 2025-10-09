from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.spec_limit.api import spec_limit_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(spec_limit_api, "/spec_limit")
