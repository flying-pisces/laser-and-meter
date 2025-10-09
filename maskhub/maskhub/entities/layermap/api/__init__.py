import json
from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.entities.layermap.api import parsers, schemas
from maskhub.core.auth.startup import require_api_token


layermap_api = Namespace("layermaps", "Color GDS elements")


@layermap_api.route("/", endpoint="layermaps")
class LayerMapsResource(Resource):
    def get(self):
        """List all layermaps"""
        layermaps = models.Layermap.query.all()
        return schemas.Layermap(many=True).dump(layermaps)

    @layermap_api.expect(parsers.layermap)
    @layermap_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Create a layermap"""
        args = parsers.layermap.parse_args()
        layermap = models.Layermap(
            name=args["name"],
            description=args["description"],
            raw=args["mapping"],
            mapping=json.loads(args["mapping"]),
        )
        models.db.session.add(layermap)
        models.db.session.commit()

        # Return the layermap
        return schemas.Layermap().dump(layermap)
