from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for spec limits"""

    model = models.SpecLimit
    preview_template = "spec_limit/preview.html"
    suggested_searches = {
        "Latest": "is_latest:true",
        "All": "",
    }
