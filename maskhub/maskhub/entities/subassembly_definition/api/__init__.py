from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.entities.fiber_array_unit.api.schemas import FiberArrayUnit
from maskhub.entities.subassembly_definition.api import parsers
from maskhub.entities.optical_path.api.schemas import OpticalPath
from maskhub.entities.subdie.api.schemas import Subdie
from maskhub.core.associations import associate_dependents_to_reference_model
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token


subassemblydefinition_api = Namespace("subassemblydefinitions", "Design of a subassembly according to which buils shall be built")


@subassemblydefinition_api.route("/<id>/opticalpaths", endpoint="subassemblydefinitions_opticalpath_association")
class SubassemblyDefinitionOpticalPathAssociationResource(Resource):
    def get(self, id):
        subassembly_definition = models.SubassemblyDefinition.query.get_or_404(id)
        return OpticalPath(many=True).dump(subassembly_definition.optical_paths)

    @subassemblydefinition_api.expect(parsers.subassemblydefinition_opticalpath_association)
    @subassemblydefinition_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self, id):
        subassembly_definition = models.SubassemblyDefinition.query.get_or_404(id)
        optical_path_ids = parsers.subassemblydefinition_opticalpath_association.parse_args()["optical_path_ids"]
        association_rows = [{"dependent_model": models.OpticalPath, "dependent_ids": optical_path_ids}]
        associate_dependents_to_reference_model(subassembly_definition, association_rows)
        return {"success": 200}

    @subassemblydefinition_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def delete(self, id):
        subassembly_definition = models.SubassemblyDefinition.query.get_or_404(id)
        association_rows = [{"dependent_model": models.OpticalPath, "dependent_ids": []}]
        associate_dependents_to_reference_model(subassembly_definition, association_rows)
        return {"success": 200}


@subassemblydefinition_api.route("/<id>/subdies", endpoint="subassemblydefinitions_subdie_association")
class SubassemblyDefinitionSubdieAssociationResource(Resource):
    def get(self, id):
        subassembly_definition = models.SubassemblyDefinition.query.get_or_404(id)
        return Subdie(many=True).dump(subassembly_definition.subdies)

    @subassemblydefinition_api.expect(parsers.subassemblydefinition_subdie_association)
    @subassemblydefinition_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self, id):
        subassembly_definition = models.SubassemblyDefinition.query.get_or_404(id)
        subdie_ids = parsers.subassemblydefinition_subdie_association.parse_args()["subdie_ids"]
        association_rows = [{"dependent_model": models.Subdie, "dependent_ids": subdie_ids}]
        associate_dependents_to_reference_model(subassembly_definition, association_rows)
        return {"success": 200}

    @subassemblydefinition_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def delete(self, id):
        subassembly_definition = models.SubassemblyDefinition.query.get_or_404(id)
        association_rows = [{"dependent_model": models.Subdie, "dependent_ids": []}]
        associate_dependents_to_reference_model(subassembly_definition, association_rows)
        return {"success": 200}


@subassemblydefinition_api.route("/<id>/fiber_array_units", endpoint="subassemblydefinitions_fiber_array_unit_association")
class SubassemblyDefinitionFAUAssociationResource(Resource):
    def get(self, id):
        subassembly_definition = models.SubassemblyDefinition.query.get_or_404(id)
        return FiberArrayUnit(many=True).dump(subassembly_definition.fiber_array_units)

    @subassemblydefinition_api.expect(parsers.subassemblydefinition_fiber_array_unit_association)
    @subassemblydefinition_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self, id):
        subassembly_definition = models.SubassemblyDefinition.query.get_or_404(id)
        fiber_array_unit_ids = parsers.subassemblydefinition_fiber_array_unit_association.parse_args()["fiber_array_unit_ids"]
        association_rows = [{"dependent_model": models.FiberArrayUnit, "dependent_ids": fiber_array_unit_ids}]
        associate_dependents_to_reference_model(subassembly_definition, association_rows)
        return {"success": 200}

    @subassemblydefinition_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def delete(self, id):
        subassembly_definition = models.SubassemblyDefinition.query.get_or_404(id)
        association_rows = [{"dependent_model": models.FiberArrayUnit, "dependent_ids": []}]
        associate_dependents_to_reference_model(subassembly_definition, association_rows)
        return {"success": 200}
