from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.data_set.api import dataset_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(dataset_api, "/datasets")
