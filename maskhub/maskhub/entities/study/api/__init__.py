from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.entities.study.api import parsers, schemas
from maskhub.entities.study.frontend import add_studies_to_mask
from maskhub.core.auth.startup import require_api_token


study_api = Namespace("studies", "Mask Studies")


@study_api.route("/", endpoint="studies")
class StudiesResource(Resource):
    def get(self):
        """List all studies"""
        studies = models.Study.query.all()
        return schemas.Study(many=True).dump(studies)

    @study_api.expect(parsers.study)
    @study_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Define studies on a mask"""
        args = parsers.study.parse_args()
        mask = models.Mask.query.get(args["mask_id"])
        add_studies_to_mask(mask.id)

        return schemas.Study().dump(mask.studies)
