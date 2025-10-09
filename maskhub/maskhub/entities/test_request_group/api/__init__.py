from flask_restx import abort, Resource, Namespace

from maskhub import models
from maskhub.entities.test_request_group.api import parsers, schemas
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.test_request_group.crud import edit_test_request_group

test_request_group_api = Namespace("testrequestgroups", "Group of test requests.")


@test_request_group_api.route("/<id>", endpoint="testrequestgroup")
class TestRequestGroupResource(Resource):
    def get(self, id):
        test_request_group = models.TestRequestGroup.query.get_or_404(id)
        return schemas.TestRequestGroup().dump(test_request_group)

    @test_request_group_api.expect(parsers.testrequestgroup)
    @test_request_group_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def put(self, id):
        test_request_group = models.TestRequestGroup.query.get_or_404(id)
        try:
            test_request_group = edit_test_request_group(test_request_group.id)
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        return schemas.TestRequestGroup().dump(test_request_group)
