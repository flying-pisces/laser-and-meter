from maskhub import models
from maskhub.core import search


class Search(search.Search):
    model = models.MetrologyStation
    include_new_link = False
    placeholder = """e.g. name:MBE status_code:"Productive" """
    preview_template = "metrologystation/preview.html"
