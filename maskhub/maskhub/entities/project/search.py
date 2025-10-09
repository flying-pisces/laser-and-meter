from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for projects"""

    model = models.Project
    preview_template = "project/preview.html"
    placeholder = "e.g. hulk2 lot:UPQV43004 mask:maskname wafer:wafername"
