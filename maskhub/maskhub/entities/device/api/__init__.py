from flask import abort, current_app, request
from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.core.api.v2 import search
from maskhub.entities.device.api import parsers, schemas
from maskhub.core.auth.startup import require_api_token


device_api = Namespace("devices", "Devices")


@device_api.route("/", endpoint="devices")
class DevicesResource(Resource):
    """Devices"""

    def get(self):
        """Get Devices matching criteria
        A free-form search which allows you search for various combinations.
        You can search for multiple values for the same field using comma separated list

        Examples:

            /devices/?cell_name=SNSPD1_NW44_4_B&mask_id=884
        """
        # convert comma separated args
        args = {k: v.split(",") if "," in v else v for (k, v) in request.args.items()}
        if not args:
            abort(406, "must provide some search criteria")

        device_search = search.Search(app=current_app, model=models.Device)
        device_search.top = None
        device_search.columns = [models.Device]
        query, args, unmatched_args = device_search.query(args, None)
        devices = query.all()
        return schemas.Device(many=True).dump(devices)

    @device_api.expect(parsers.device)
    @device_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Create a new Device"""
        args = parsers.device.parse_args()
        device = models.Device(**args)
        models.db.session.add(device)
        models.db.session.commit()
        return schemas.Device().dump(device)
