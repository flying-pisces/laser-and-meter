from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for dies"""

    model = models.Die
    preview_template = "die/preview.html"
    placeholder = 'e.g. "2_3" x=2 y=3 wafer.name=ABC lot:"ABC DEF" lot.id=123 \
project:hulk'
