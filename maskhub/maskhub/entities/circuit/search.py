from maskhub import models
from maskhub.core import search


class Search(search.Search):
    model = models.Circuit
    preview_template = "circuit/preview.html"
