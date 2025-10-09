from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.SubassemblyDefinition
    preview_template = "subassembly_definition/preview.html"
    extra_buttons = "subassembly_definition/preview_buttons.html"
    placeholder = 'e.g. SAR-274 bom_name:"999-0000-20" workflow_name:"SA-011-EC[F1-C1]"'
    suggested_searches = {
        "To-Review": "!SAR approval_status:null",
        "In-Design": "!SAR bom_name:null workflow_name:null approval_status:true",
        "Completed": "!SAR bom_name!=null workflow_name!=null approval_status:true",
        "Rejected": "!SAR approval_status:false",
        "SARs": "SAR"
    }
    default = "!SAR"
