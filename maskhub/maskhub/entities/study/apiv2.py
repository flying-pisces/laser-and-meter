from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.study.api import study_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(study_api, "/studies")
