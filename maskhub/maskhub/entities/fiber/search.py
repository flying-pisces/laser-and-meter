from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.Fiber
    preview_template = "fiber/preview.html"
