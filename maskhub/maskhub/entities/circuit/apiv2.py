from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.circuit.api import circuits_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(circuits_api, "/circuits")
