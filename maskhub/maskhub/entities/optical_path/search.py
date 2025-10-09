from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.OpticalPath
    preview_template = "optical_path/preview.html"
