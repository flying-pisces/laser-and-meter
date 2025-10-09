from maskhub import models
from maskhub.core.search import Search
from maskhub.entities.subassembly_test_request.enums import Statuses


class Search(Search):
    model = models.SubassemblyTestRequest
    placeholder = 'e.g. subassembly.subassembly_definition.bom_name = "0872-39-3944" priority = "low"'
    include_new_link = True
    preview_template = "subassembly_test_request/preview.html"
    extra_buttons = "subassembly_test_request/preview_buttons.html"
    default = "status!=Rejected"
    suggested_searches = {
        status.value: f"status:{status.value}" for status in Statuses
    }

    def load_extra_data(self, subassembly_test_requests: list[models.SubassemblyTestRequest]) -> dict:
        return load_total_subassemblies(self, subassembly_test_requests)


def load_total_subassemblies(obj, subassembly_test_requests: list[models.SubassemblyTestRequest]) -> dict:
    total_subassemblies_requested = {
        subassembly_tr.id: len(subassembly_tr.subassemblies) for subassembly_tr in subassembly_test_requests
    }
    return dict(total_subassemblies_requested=total_subassemblies_requested)
