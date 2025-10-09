from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.Port
    preview_template = "port/preview.html"
