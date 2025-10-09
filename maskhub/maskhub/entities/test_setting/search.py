from maskhub import models
from maskhub.core import search


class Search(search.Search):
    model = models.TestSetting
