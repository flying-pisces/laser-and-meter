from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.layermap.api import layermap_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(layermap_api, "/layermaps")
