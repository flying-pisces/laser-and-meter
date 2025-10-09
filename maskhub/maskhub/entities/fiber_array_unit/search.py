from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.FiberArrayUnit
    preview_template = "fiber_array_unit/preview.html"
