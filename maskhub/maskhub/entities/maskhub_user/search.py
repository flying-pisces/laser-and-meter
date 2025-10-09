from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for users"""

    model = models.MaskhubUser
    preview_template = "maskhub_user/preview.html"
    include_new_link = False
    placeholder = "e.g. username"
