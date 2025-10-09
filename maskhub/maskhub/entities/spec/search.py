from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for specs"""

    model = models.Spec
    preview_template = "spec/preview.html"
    extra_buttons = "spec/search_buttons.html"
