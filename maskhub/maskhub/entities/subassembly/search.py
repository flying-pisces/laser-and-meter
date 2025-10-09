from maskhub import models
from maskhub.core import search
from maskhub.entities.subassembly.mes_queries import get_current_workflow_steps


class Search(search.Search):
    model = models.Subassembly
    preview_template = "subassembly/preview.html"
    extra_buttons = "subassembly/preview_buttons.html"
    placeholder = 'e.g. BR-281 product_name="820-0244-00"'
    include_new_link = False

    def load_extra_data(self, subassemblies: list[models.Subassembly]) -> dict:
        return get_workflow_step_mapping(self, subassemblies)


def get_workflow_step_mapping(obj, rows: list[models.Subassembly]) -> dict:
    try:
        subassembly_names = [s.name for s in rows]
        subassembly_request_names = [f"SAR-{subassembly.subassembly_request.id}" for subassembly in rows]
        workflow_step_mapping = get_current_workflow_steps(subassembly_names, subassembly_request_names)
        workflow_step_mapping = {wsm["Subassembly"]: wsm["Current Workflow"] for wsm in workflow_step_mapping}
    except Exception:
        workflow_step_mapping = {}
    return dict(workflow_step_mapping=workflow_step_mapping)
