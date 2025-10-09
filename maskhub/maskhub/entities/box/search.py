from maskhub import models
from maskhub.core import search


class Search(search.Search):
    model = models.Box
    preview_template = "box/preview.html"
    suggested_searches = {
        "Assembled": "assembled:true",
        "Production": "experimental:false",
        "Experimental": "experimental:true",
        "Disassembled": "assembled:false",
    }
