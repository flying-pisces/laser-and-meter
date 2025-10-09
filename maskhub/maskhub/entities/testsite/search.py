from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for wafermaps"""

    model = models.Testsite
    preview_template = "testsite/preview.html"
    placeholder = "e.g. hulk project:hulk"
