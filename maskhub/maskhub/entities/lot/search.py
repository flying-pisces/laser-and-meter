from maskhub.core.search import Search
from maskhub import models


class Search(Search):
    """Search for lots"""

    model = models.Lot
    preview_template = "lot/preview.html"
    placeholder = "e.g. ABC !DE timestamp<2021-01-01 foundry:gf project:hulk"
