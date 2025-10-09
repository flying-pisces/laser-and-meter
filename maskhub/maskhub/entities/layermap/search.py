from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for devices"""

    model = models.Layermap
    placeholder = "e.g. gf mask:123"
