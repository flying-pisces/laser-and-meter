from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for subdie"""

    model = models.Subdie
    preview_template = "subdie/preview.html"
