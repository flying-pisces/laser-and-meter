from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for cells"""

    model = models.Cell
    preview_template = "cell/preview.html"
    include_new_link = False
    default = "cell.visible=true"
    placeholder = "e.g. ring reso meta.radius>20 mask:abc"
