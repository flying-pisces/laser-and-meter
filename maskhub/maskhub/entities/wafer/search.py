from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.Wafer
    preview_template = "wafer/preview.html"
    placeholder = "e.g. lot:ABC lot.id=123 lot.timestamp>2021-01-01 \
project:hulk lot.foundry=gf project.owner:alice"
    extra_buttons = "wafer/search_buttons.html"
