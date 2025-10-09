from maskhub import models
from maskhub.core import search


class Search(search.Search):
    model = models.MetrologyStep
    include_new_link = False
