from flask_restx import abort, Resource, Namespace
from maskhub import models
from maskhub.entities.subassembly_test_request.api import parsers, schemas
from maskhub.entities.subassembly_test_request.crud import (
    create_subassembly_test_request,
    edit_subassembly_test_request
)
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token


subassembly_test_request_api = Namespace(
    "subassemblytestrequests",
    "Stores the reference to a request for Subsystem Validation team to set up and run on specific subassemblies."
)


@subassembly_test_request_api.route("/", endpoint="subassemblytestrequests")
class SubassemblyTestRequestsResource(Resource):
    @subassembly_test_request_api.expect(parsers.subassembly_test_requests)
    @subassembly_test_request_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def post(self):
        try:
            subassembly_test_request = create_subassembly_test_request()
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        return schemas.SubassemblyTestRequest().dump(subassembly_test_request)

    def get(self):
        subassembly_test_requests = models.SubassemblyTestRequest.query.all()
        return schemas.SubassemblyTestRequest(many=True).dump(subassembly_test_requests)


@subassembly_test_request_api.route("/<id>", endpoint="subassemblytestrequest")
class SubassemblyTestRequestResource(Resource):
    def get(self, id):
        subassembly_test_request = models.SubassemblyTestRequest.query.get_or_404(id)
        return schemas.SubassemblyTestRequest().dump(subassembly_test_request)

    @subassembly_test_request_api.expect(parsers.subassembly_test_requests)
    @subassembly_test_request_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def put(self, id):
        subassembly_test_request = models.SubassemblyTestRequest.query.get_or_404(id)
        try:
            subassembly_test_request = edit_subassembly_test_request(subassembly_test_request.id)
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        return schemas.SubassemblyTestRequest().dump(subassembly_test_request)
