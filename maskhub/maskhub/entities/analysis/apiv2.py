from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.analysis.api import analysis_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(analysis_api, "/analysis")
