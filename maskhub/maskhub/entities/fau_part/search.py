from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.FauPart
    preview_template = "fau_part/preview.html"
