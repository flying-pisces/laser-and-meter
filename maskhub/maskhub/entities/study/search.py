from maskhub import models
from maskhub.core import search


class Search(search.Search):
    """Search for mask studies"""

    model = models.Study
    include_new_link = False
