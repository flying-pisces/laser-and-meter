from maskhub import models
from maskhub.core import search


class Search(search.Search):
    model = models.TestMethod
    preview_template = "test_method/preview.html"
    include_new_link = False
