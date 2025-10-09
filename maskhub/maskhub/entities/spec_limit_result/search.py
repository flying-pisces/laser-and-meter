from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for spec limit results"""

    model = models.SpecLimitResult
    include_new_link = False
    preview_template = "speclimitresult/preview.html"
