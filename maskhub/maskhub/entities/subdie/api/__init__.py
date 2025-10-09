from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.entities.subdie.api import parsers
from maskhub.entities.standard_test.api.schemas import StandardTest
from maskhub.core.associations import associate_dependents_to_reference_model
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token

subdie_api = Namespace("subdies", "Abstract cut-off piece")


@subdie_api.route("/<id>/standard_tests", endpoint="standard_test_subdie_association")
class StandardTestSubdiehAssociationResource(Resource):
    def get(self, id):
        subdie_definition = models.Subdie.query.get_or_404(id)
        return StandardTest(many=True).dump(subdie_definition.standard_tests)

    @subdie_api.expect(parsers.standard_test_subdie_association)
    @subdie_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self, id):
        subdie_definition = models.Subdie.query.get_or_404(id)
        standard_test_ids = parsers.standard_test_subdie_association.parse_args()["standard_test_ids"]
        association_rows = [{"dependent_model": models.StandardTest, "dependent_ids": standard_test_ids}]
        associate_dependents_to_reference_model(subdie_definition, association_rows)
        return {"success": 200}

    @subdie_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def delete(self, id):
        subdie_definition = models.Subdie.query.get_or_404(id)
        association_rows = [{"dependent_model": models.StandardTest, "dependent_ids": []}]
        associate_dependents_to_reference_model(subdie_definition, association_rows)
        return {"success": 200}
