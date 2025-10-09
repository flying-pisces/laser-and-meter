from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.Mask
    preview_template = "mask/preview.html"
    placeholder = "e.g. hulk owner:rila has_gds=true"
