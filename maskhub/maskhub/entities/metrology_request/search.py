from maskhub import models
from maskhub.core import search


class Search(search.Search):
    model = models.MetrologyRequest
    preview_template = "metrologyrequest/preview.html"
    include_new_link = True
    placeholder = """e.g. wafer_name:123456789AB chip:10 status_code:"In Progress" """
