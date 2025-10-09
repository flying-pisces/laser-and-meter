from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.optical_path.api import parsers
from maskhub.core.associations import associate_dependents_to_reference_model
from maskhub.entities.subassembly_definition.api.schemas import SubassemblyDefinition
from sqlalchemy import select


opticalpath_api = Namespace("opticalpaths", "Optical Path definition")


@opticalpath_api.route("/<id>/subassemblydefinitions", endpoint="opticalpaths_subassemblydefinition_association")
class OpticalPathSubassemblyDefinitionAssociationResource(Resource):
    def get(self, id):
        optical_path = models.OpticalPath.query.get_or_404(id)
        return SubassemblyDefinition(many=True).dump(optical_path.subassembly_definitions)

    @opticalpath_api.expect(parsers.optical_path_subassembly_definition_association)
    @opticalpath_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self, id):
        optical_path = models.OpticalPath.query.get_or_404(id)
        subassembly_definition_ids = (
            parsers.optical_path_subassembly_definition_association.parse_args()["subassembly_definition_ids"]
        )
        association_rows = [{"dependent_model": models.SubassemblyDefinition, "dependent_ids": subassembly_definition_ids}]
        associate_dependents_to_reference_model(optical_path, association_rows)
        return {"success": 200}

    @opticalpath_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def delete(self, id):
        optical_path = models.OpticalPath.query.get_or_404(id)
        association_rows = [{"dependent_model": models.SubassemblyDefinition, "dependent_ids": []}]
        associate_dependents_to_reference_model(optical_path, association_rows)
        return {"success": 200}


@opticalpath_api.route("/<id>/segments", endpoint="opticalpaths_segments")
class OpticalSegmentsResource(Resource):
    def get(self, id):
        optical_path = models.OpticalPath.query.get_or_404(id)
        query = (
            select(
                models.optical_path_segment_association.c.port_id,
                models.optical_path_segment_association.c.fiber_id,
                models.optical_path_segment_association.c.order,
                models.optical_path_segment_association.c.meta,
            )
            .where(models.optical_path_segment_association.c.optical_path_id == optical_path.id)
            .order_by(models.optical_path_segment_association.c.order.asc())
            .distinct()
        )
        segments = []
        results = models.db.session.execute(query).fetchall()
        if results:
            for r in results:
                if r[0]:
                    segment_type = "port"
                elif r[1]:
                    segment_type = "fiber"
                segments.append({"segment_type": segment_type, "id": r[0] or r[1], "order": r[2], "meta": r[3]})

        return segments
