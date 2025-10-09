from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.cell.api import cell_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(cell_api, "/cells")
