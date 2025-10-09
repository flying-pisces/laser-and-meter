from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for labels"""

    model = models.Label
    preview_template = "label/preview.html"
    include_new_link = False
    placeholder = "e.g. type=optical text:align x>100 is_input=true \
mask:maskname project:projectname device:devicename"
    default_filters = {str: models.Label.text}
