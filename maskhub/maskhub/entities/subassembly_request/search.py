from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.SubassemblyRequest
    placeholder = 'e.g. subassemblydefinition.bom_name = "0872-39-3944" quantity > 6'
    include_new_link = True
    preview_template = "subassembly_request/preview.html"
    extra_buttons = "subassembly_request/preview_buttons.html"
    suggested_searches = {
        "Approved": "is_approved:true",
        "Not Approved": "is_approved:false",
        "Missing BOM": 'subassemblydefinition.bom_name = ""',
    }
    default = "is_approved:false"
