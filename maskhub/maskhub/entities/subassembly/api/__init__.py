from flask_restx import abort, Resource, Namespace
from maskhub import models
from maskhub.entities.chip.api import schemas as chip_schema
from maskhub.entities.subassembly.api import schemas as sa_schema
from maskhub.entities.subassembly.frontend import get_objects_in_mes_subassembly_hierarchy
from maskhub.entities.subassembly.mes_queries import (
    get_subassemblies_and_chips_in_hierarchy,
    get_current_workflow_steps
)

subassemblies_api = Namespace("subassemblies", "Subassembly that makes up a subassembly definition")


@subassemblies_api.route("/<id>/current_workflow_step", endpoint="subassemblies_current_workflow_step")
class SubassemblyCurrentWorkflowStepResource(Resource):
    def get(self, id):
        subassembly = models.Subassembly.query.get_or_404(id)
        results = get_current_workflow_steps([subassembly.name])
        if not results:
            abort(404, "Could not connect to MES.")
        return results[0]["Current Workflow Step"]


@subassemblies_api.route("/<id>/chips_in_hierarchy", endpoint="subassemblies_chips_in_hierarchy")
class SubassemblyChipsInHierarchy(Resource):
    def get(self, id):
        subassembly = models.Subassembly.query.get_or_404(id)
        results = get_subassemblies_and_chips_in_hierarchy(subassembly.name)
        if results is None:
            abort(404, "Could not connect to MES.")
        chips = (
            get_objects_in_mes_subassembly_hierarchy(subassembly, "chip_serial_number", models.Chip.model_name).all()
        )
        return chip_schema.Chip(many=True).dump(chips)


@subassemblies_api.route("/<id>/subassemblies_in_hierarchy", endpoint="subassemblies_in_hierarchy")
class SubassemblyHierarchy(Resource):
    def get(self, id):
        subassembly = models.Subassembly.query.get_or_404(id)
        results = get_subassemblies_and_chips_in_hierarchy(subassembly.name)
        if results is None:
            abort(404, "Could not connect to MES.")
        subassemblies = (
            get_objects_in_mes_subassembly_hierarchy(subassembly, "subassembly", models.Subassembly.model_name).all()
        )
        return sa_schema.Subassembly(many=True).dump(subassemblies)
