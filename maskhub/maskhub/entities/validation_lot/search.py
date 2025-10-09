from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.ValidationLot
    preview_template = "validation_lot/preview.html"
    placeholder = "e.g. VTP-AT.GF1 mask:Daredevil flow_type: Full-Flow"
