import json
from datetime import datetime, timezone
from flask import abort, jsonify, request
from flask_restx import Namespace, Resource
from json.decoder import JSONDecodeError
from maskhub import models
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.test_station.utilization import get_utilization_table
from maskhub.entities.test_station.api import parsers
from maskhub.frontend.formats import convert_to_json_compatible
from sqlalchemy.orm.attributes import flag_modified


teststation_api = Namespace("teststations", "Test stations")


@teststation_api.route("/<id>/utilization", endpoint="test_station_utilization")
class TestStationUtilizationResource(Resource):
    """Test station utiliation"""

    def get(self, id):
        """Fetches utilization data for a teststation"""

        teststation = models.TestStation.query.get_or_404(id)
        table = get_utilization_table(teststation)
        table = sorted(table, key=lambda x: x["time"])
        times = [int(row["time"].strftime("%s")) for row in table]
        measurements = [row["measurements"] for row in table]
        heartbeats = [row["heartbeats"] for row in table]
        errors = [row["errors"] for row in table]
        data = [times, measurements, heartbeats, errors]
        return jsonify(data)


@teststation_api.route("/<id>/signal", endpoint="test_station_signal")
class TestStationSignalResource(Resource):
    @teststation_api.expect(parsers.teststation_signal)
    @teststation_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self, id):
        args = parsers.teststation_signal.parse_args()
        hostname = args["hostname"]

        teststation = models.TestStation.query.get_or_404(id)
        teststation.hostname = hostname
        teststation.signal = datetime.now(tz=timezone.utc)
        if args["meta"]:
            try:
                teststation.meta = json.loads(convert_to_json_compatible(args["meta"]))
                flag_modified(teststation, "meta")
            except JSONDecodeError as e:
                abort(400, f"Problem parsing JSON meta: {str(e)}.")
        if args["version"]:
            teststation.version = args["version"]
        models.db.session.add(teststation)
        models.db.session.commit()
        return {
            "id": teststation.id,
            "requestor_address": request.remote_addr,
        }
